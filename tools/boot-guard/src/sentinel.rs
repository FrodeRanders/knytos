#![cfg_attr(target_os = "uefi", no_std)]
#![cfg_attr(target_os = "uefi", no_main)]
#[cfg(target_os = "uefi")]
extern crate alloc;
#[cfg(target_os = "uefi")]
mod files;
#[cfg(not(target_os = "uefi"))]
fn main() {
    panic!("boot sentinel requires a UEFI target");
}
#[cfg(target_os = "uefi")]
#[uefi::entry]
fn main() -> uefi::Status {
    uefi::helpers::init().unwrap();
    let returning = match verify_snapshot() {
        Ok(value) => value,
        Err(status) => {
            uefi::println!("KNYTOS_BOOT_SENTINEL rejected {:?}", status);
            stop(status);
        }
    };
    uefi::println!("KNYTOS_BOOT_SENTINEL snapshot verified");
    if returning {
        uefi::println!("KNYTOS_BOOT_SENTINEL returned");
        return uefi::Status::SUCCESS;
    }
    uefi::println!("KNYTOS_BOOT_SENTINEL entered");
    stop(uefi::Status::SUCCESS)
}
#[cfg(target_os = "uefi")]
fn stop(status: uefi::Status) -> ! {
    uefi::runtime::reset(uefi::runtime::ResetType::SHUTDOWN, status, None);
    loop {
        core::hint::spin_loop();
    }
}
#[cfg(target_os = "uefi")]
fn verify_snapshot() -> Result<bool, uefi::Status> {
    use knytos_launch::trust::{
        self,
        installation::{
            self,
            BootArtifacts,
            CommitOutcome,
            OpenMode,
            ProtectedStore,
            Record,
            Session,
        },
        signed_policy::BootstrapKey,
    };
    use uefi::{
        Status,
        boot,
        cstr16,
        proto::device_path::{
            DevicePath,
            DeviceSubType,
            DeviceType,
        },
    };
    // This consumer trusts only its authenticated parent's memory-backed device.
    // Reading a record from an arbitrary filesystem is not protected enrollment.
    struct Snapshot(Record);
    impl ProtectedStore for Snapshot {
        fn read_resolved(&mut self) -> Result<Option<Record>, installation::Error> {
            Ok(Some(self.0))
        }

        fn compare_exchange(&mut self, _: Option<&Record>, _: &Record) -> CommitOutcome {
            CommitOutcome::Rejected
        }
    }
    {
        let device = {
            let image = boot::open_protocol_exclusive::<uefi::proto::loaded_image::LoadedImage>(
                boot::image_handle(),
            )
            .map_err(|e| e.status())?;
            image.device().ok_or(Status::NOT_FOUND)?
        };
        let path = boot::open_protocol_exclusive::<DevicePath>(device).map_err(|e| e.status())?;
        if !path.node_iter().any(|n| {
            n.device_type() == DeviceType::MEDIA && n.sub_type() == DeviceSubType::MEDIA_RAM_DISK
        }) {
            return Err(Status::SECURITY_VIOLATION);
        }
    }
    let mut fs = boot::get_image_file_system(boot::image_handle()).map_err(|e| e.status())?;
    let mut root = fs.open_volume().map_err(|e| e.status())?;
    let record = files::read(&mut root, cstr16!("\\INSTALL.BIN"), 512)?;
    let record: Record = record.as_slice().try_into().map_err(|_| Status::BAD_BUFFER_SIZE)?;
    let policy = files::read(&mut root, cstr16!("\\POLICY.BIN"), 328)?;
    if policy != record[48..376] {
        return Err(Status::SECURITY_VIOLATION);
    }
    let loader = files::read(&mut root, cstr16!("\\LOADER.EFI"), 8 * 1024 * 1024)?;
    let config = files::read(&mut root, cstr16!("\\limine.conf"), 64 * 1024)?;
    let kernel = files::read(&mut root, cstr16!("\\KERNEL.ELF"), 64 * 1024 * 1024)?;
    let management = match files::read(&mut root, cstr16!("\\MANAGE.BIN"), 128 * 1024) {
        Ok(data) => Some(data),
        Err(Status::NOT_FOUND) => None,
        Err(status) => return Err(status),
    };
    let mut store = Snapshot(record);
    let bootstrap =
        BootstrapKey::new(knytos_boot_guard::BOOTSTRAP).map_err(|_| Status::SECURITY_VIOLATION)?;
    let cluster = trust::cluster_id(knytos_boot_guard::CLUSTER).unwrap();
    let mut session = Session::open(&mut store, &bootstrap, cluster, OpenMode::Installed)
        .map_err(|_| Status::SECURITY_VIOLATION)?;
    let inputs = BootArtifacts {
        loader: &loader,
        configuration: &config,
        kernel: &kernel,
        management: management.as_deref(),
    };
    let _selected = session.select(&inputs).map_err(|_| Status::SECURITY_VIOLATION)?;
    Ok(config == b"return-to-guard\n")
}
