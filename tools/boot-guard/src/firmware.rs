//! Public development fixture. No production enrollment, TPM identity binding,
//! recipient key release or Knytos kernel publication occurs in this executable.
use alloc::vec::Vec;
use core::mem::MaybeUninit;

use knytos_launch::trust::{
    installation::{
        self,
        BootArtifacts,
        OpenMode,
        Session,
        nv::NvStore,
        tpm2::{
            RESPONSE_CAPACITY,
            ReadOnlyNv,
            SubmitCommand,
        },
    },
    signed_policy::BootstrapKey,
};
use uefi::{
    CStr16,
    Status,
    boot::{
        self,
        LoadImageSource,
        ScopedProtocol,
    },
    cstr16,
    proto::{
        device_path::{
            DevicePath,
            build::{
                DevicePathBuilder,
                media::FilePath,
            },
        },
        loaded_image::LoadedImage,
        media::file::{
            Directory,
            File,
            FileAttribute,
            FileInfo,
            FileMode,
        },
        tcg::v2::Tcg,
    },
};
use zeroize::Zeroizing;

// Public fixture identities match the independent host installation fixtures.
const BOOTSTRAP: [u8; 32] = [
    67, 4, 107, 254, 64, 146, 179, 233, 73, 148, 234, 218, 21, 220, 194, 13, 138, 170, 7, 182, 88,
    253, 57, 84, 235, 142, 14, 251, 139, 220, 165, 222,
];
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
const LOADER: &CStr16 = cstr16!("\\knytos\\LOADER.EFI");

#[derive(Debug)]
pub enum GuardError {
    Files(Status),
    TpmUnavailable,
    State(installation::Error),
    Size,
    Allocation,
    Path,
    Load(Status),
    Returned,
}
impl core::fmt::Display for GuardError {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        match self {
            Self::Files(status) => write!(f, "Files({status:?})"),
            Self::State(error) => write!(f, "State({error:?})"),
            Self::Load(status) => write!(f, "Load({status:?})"),
            Self::TpmUnavailable => f.write_str("TpmUnavailable"),
            Self::Size => f.write_str("Size"),
            Self::Allocation => f.write_str("Allocation"),
            Self::Path => f.write_str("Path"),
            Self::Returned => f.write_str("Returned"),
        }
    }
}
struct ChildImage(Option<uefi::Handle>);
impl ChildImage {
    fn close(mut self) -> Result<(), GuardError> {
        let handle = self.0.take().expect("owned loaded image");
        // One consuming attempt. An error is terminal and Drop cannot resubmit it.
        boot::unload_image(handle).map_err(|e| GuardError::Load(e.status()))
    }
}
impl Drop for ChildImage {
    fn drop(&mut self) {
        if let Some(handle) = self.0.take() {
            let _ = boot::unload_image(handle);
        }
    }
}
struct FirmwareCommand(ScopedProtocol<Tcg>);
impl SubmitCommand for FirmwareCommand {
    fn submit(
        &mut self,
        command: &[u8],
        response: &mut [u8],
    ) -> Result<usize, installation::Error> {
        self.0.submit_command(command, response).map_err(|_| installation::Error::Storage)?;
        let size = response.get(2..6).ok_or(installation::Error::TpmMalformedResponse)?;
        let size = u32::from_be_bytes(size.try_into().unwrap()) as usize;
        if size > response.len() {
            return Err(installation::Error::TpmMalformedResponse);
        }
        Ok(size)
    }
}
#[repr(align(8))]
struct Info([u8; 1024]);
fn read(root: &mut Directory, path: &CStr16, limit: usize) -> Result<Vec<u8>, GuardError> {
    let handle = root
        .open(path, FileMode::Read, FileAttribute::empty())
        .map_err(|e| GuardError::Files(e.status()))?;
    let mut file = handle.into_regular_file().ok_or(GuardError::Size)?;
    let mut info = Info([0; 1024]);
    let size = file
        .get_info::<FileInfo>(&mut info.0)
        .map_err(|e| GuardError::Files(e.status()))?
        .file_size();
    let size = usize::try_from(size).map_err(|_| GuardError::Size)?;
    if size == 0 || size > limit {
        return Err(GuardError::Size);
    }
    let mut bytes = Vec::new();
    bytes.try_reserve_exact(size).map_err(|_| GuardError::Allocation)?;
    bytes.resize(size, 0);
    let mut offset = 0;
    while offset < size {
        let count = file.read(&mut bytes[offset..]).map_err(|e| GuardError::Files(e.status()))?;
        if count == 0 || count > size - offset {
            return Err(GuardError::Size);
        }
        offset += count;
    }
    let mut extra = [0; 1];
    if file.read(&mut extra).map_err(|e| GuardError::Files(e.status()))? != 0 {
        return Err(GuardError::Size);
    }
    Ok(bytes)
}
pub fn guard() -> Result<(), GuardError> {
    let tpm = boot::get_handle_for_protocol::<Tcg>().map_err(|_| GuardError::TpmUnavailable)?;
    let mut protocol =
        boot::open_protocol_exclusive::<Tcg>(tpm).map_err(|_| GuardError::TpmUnavailable)?;
    let capability = protocol.get_capability().map_err(|_| GuardError::TpmUnavailable)?;
    if !capability.tpm_present()
        || capability.max_command_size < 67
        || usize::from(capability.max_response_size) < RESPONSE_CAPACITY
    {
        return Err(GuardError::TpmUnavailable);
    }
    // Public, disposable fixture authorization, excluded from production APIs.
    let authorization = Zeroizing::new([55; 32]);
    let reader = ReadOnlyNv::new(FirmwareCommand(protocol), INDICES, &authorization)
        .map_err(GuardError::State)?;
    let mut store = NvStore::installed(reader).map_err(GuardError::State)?;
    let bootstrap = BootstrapKey::new(BOOTSTRAP).map_err(|e| GuardError::State(e.into()))?;
    let cluster = knytos_launch::trust::cluster_id(b"installation-tests").unwrap();
    let mut session = Session::open(&mut store, &bootstrap, cluster, OpenMode::Installed)
        .map_err(GuardError::State)?;
    let mut filesystem = boot::get_image_file_system(boot::image_handle())
        .map_err(|e| GuardError::Files(e.status()))?;
    let mut root = filesystem.open_volume().map_err(|e| GuardError::Files(e.status()))?;
    let loader = read(&mut root, LOADER, 8 * 1024 * 1024)?;
    let configuration = read(&mut root, cstr16!("\\knytos\\limine.conf"), 64 * 1024)?;
    let kernel = read(&mut root, cstr16!("\\knytos\\kernel.elf"), 64 * 1024 * 1024)?;
    let management = match read(&mut root, cstr16!("\\knytos\\management.bin"), 128 * 1024) {
        Ok(value) => Some(value),
        Err(GuardError::Files(Status::NOT_FOUND)) => None,
        Err(e) => return Err(e),
    };
    let artifacts = BootArtifacts {
        loader: &loader,
        configuration: &configuration,
        kernel: &kernel,
        management: management.as_deref(),
    };
    let selected = session.select(&artifacts).map_err(GuardError::State)?;
    uefi::println!(
        "KNYTOS_BOOT_GUARD selected policy={}",
        selected.policy().policy().public().sequence
    );
    let image = boot::open_protocol_exclusive::<LoadedImage>(boot::image_handle())
        .map_err(|_| GuardError::Path)?;
    let device = image.device().ok_or(GuardError::Path)?;
    let device_path =
        boot::open_protocol_exclusive::<DevicePath>(device).map_err(|_| GuardError::Path)?;
    let mut path_storage = [MaybeUninit::uninit(); 1024];
    let mut builder = DevicePathBuilder::with_buf(&mut path_storage);
    for node in device_path.node_iter() {
        builder = builder.push(&node).map_err(|_| GuardError::Path)?;
    }
    let path = builder
        .push(&FilePath {
            path_name: LOADER,
        })
        .map_err(|_| GuardError::Path)?
        .finalize()
        .map_err(|_| GuardError::Path)?;
    // LoadImage copies the exact measured buffer. The full path supplies the
    // device context without reopening a mutable pathname for executable bytes.
    let child = ChildImage(Some(
        boot::load_image(
            boot::image_handle(),
            LoadImageSource::FromBuffer {
                buffer: selected.artifacts().loader,
                file_path: Some(path),
            },
        )
        .map_err(|e| GuardError::Load(e.status()))?,
    ));
    // Retain every input and the TPM owner through the entire child lifetime.
    let started = boot::start_image(child.0.expect("owned loaded image"));
    let _ = selected.installation_digest();
    let unloaded = child.close();
    started.map_err(|e| GuardError::Load(e.status()))?;
    unloaded?;
    Err(GuardError::Returned)
}
pub fn stop(reason: impl core::fmt::Display) -> ! {
    uefi::println!("KNYTOS_BOOT_GUARD stopped {}", reason);
    uefi::runtime::reset(uefi::runtime::ResetType::SHUTDOWN, Status::ABORTED, None);
    // Terminal policy when firmware cannot power off. No alternate loader runs.
    loop {
        core::hint::spin_loop();
    }
}
