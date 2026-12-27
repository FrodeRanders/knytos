//! Public development fixture. No production enrollment, TPM identity binding,
//! recipient key release or Knytos kernel publication occurs in this executable.
use core::mem::MaybeUninit;

use knytos_boot_guard::{
    BOOTSTRAP,
    CLUSTER,
    volume::BootVolume,
};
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
        device_path::build::{
            DevicePathBuilder,
            media::FilePath,
        },
        tcg::v2::Tcg,
    },
};
use zeroize::Zeroizing;
const INDICES: [u32; 3] = [0x1500040, 0x1500041, 0x1500042];
const LOADER: &CStr16 = cstr16!("\\knytos\\LOADER.EFI");

#[derive(Debug)]
pub enum GuardError {
    Files(Status),
    TpmUnavailable,
    State(installation::Error),
    Volume(knytos_boot_guard::volume::Error),
    RamDisk(Status),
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
            Self::Volume(error) => write!(f, "Volume({error:?})"),
            Self::RamDisk(status) => write!(f, "RamDisk({status:?})"),
            Self::Path => f.write_str("Path"),
            Self::Returned => f.write_str("Returned"),
        }
    }
}
struct ChildImage(Option<uefi::Handle>);
impl ChildImage {
    fn start(mut self) -> Result<(), GuardError> {
        let handle = self.0.expect("owned loaded application");
        let started = boot::start_image(handle);
        // EFI applications are automatically unloaded when they exit. A start
        // rejection can leave an unstarted image, so observe that exact handle.
        match boot::open_protocol_exclusive::<uefi::proto::loaded_image::LoadedImage>(handle) {
            Err(error) if error.status() == Status::INVALID_PARAMETER => {
                self.0 = None;
            }
            Ok(protocol) => {
                drop(protocol);
                if let Err(error) = boot::unload_image(handle) {
                    let _retained = self;
                    stop(GuardError::Load(error.status()));
                }
                self.0 = None;
            }
            Err(error) => {
                let _retained = self;
                stop(GuardError::Load(error.status()));
            }
        }
        started.map_err(|e| GuardError::Load(e.status()))
    }
}
// Abandonment retains firmware image ownership. An uncertain application exit
// or unload terminates in the caller's frame with disk and boot fence retained.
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
    let cluster = knytos_launch::trust::cluster_id(CLUSTER).unwrap();
    let mut session = Session::open(&mut store, &bootstrap, cluster, OpenMode::Installed)
        .map_err(GuardError::State)?;
    let mut filesystem = boot::get_image_file_system(boot::image_handle())
        .map_err(|e| GuardError::Files(e.status()))?;
    let mut root = filesystem.open_volume().map_err(|e| GuardError::Files(e.status()))?;
    let read = |root: &mut _, path: &_, limit| {
        crate::files::read(root, path, limit).map_err(GuardError::Files)
    };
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
    if !knytos_boot_guard::efi_application(selected.artifacts().loader) {
        return Err(GuardError::Load(Status::UNSUPPORTED));
    }
    let volume = BootVolume::from_selected(&selected).map_err(GuardError::Volume)?;
    let mut disk = crate::ramdisk::RamDisk::register(volume).map_err(GuardError::RamDisk)?;
    let outcome = (|| {
        disk.connect().map_err(GuardError::RamDisk)?;
        let device_path = disk.path();
        let mut path_storage = [MaybeUninit::uninit(); 1024];
        let mut builder = DevicePathBuilder::with_buf(&mut path_storage);
        for node in device_path.node_iter() {
            builder = builder.push(&node).map_err(|_| GuardError::Path)?;
        }
        let path = builder
            .push(&FilePath {
                path_name: cstr16!("\\LOADER.EFI"),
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
        let started = child.start();
        let _ = selected.installation_digest();
        started?;
        Err(GuardError::Returned)
    })();
    if let Err((status, retained)) = disk.close() {
        let _retained = retained;
        stop(GuardError::RamDisk(status));
    }
    uefi::println!("KNYTOS_BOOT_GUARD snapshot retired");
    outcome
}
pub fn stop(reason: impl core::fmt::Display) -> ! {
    uefi::println!("KNYTOS_BOOT_GUARD stopped {}", reason);
    uefi::runtime::reset(uefi::runtime::ResetType::SHUTDOWN, Status::ABORTED, None);
    // Terminal policy when firmware cannot power off. No alternate loader runs.
    loop {
        core::hint::spin_loop();
    }
}
