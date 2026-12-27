//! Minimal UEFI 2.6 RAM Disk Protocol ABI. The upstream uefi crate currently
//! has device-path nodes but no wrapper for this protocol. Firmware owns its
//! returned path. Our complete owner retains backing and protocol through use.
use core::{
    ffi::c_void,
    mem::ManuallyDrop,
    ptr,
};

use knytos_boot_guard::volume::BootVolume;
use uefi::{
    Guid,
    Handle,
    Status,
    StatusExt,
    boot::{
        self,
        ScopedProtocol,
    },
    guid,
    proto::{
        device_path::{
            DevicePath,
            FfiDevicePath,
        },
        media::{
            block::BlockIO,
            fs::SimpleFileSystem,
        },
        unsafe_protocol,
    },
};

#[repr(C)]
#[unsafe_protocol("ab38a0df-6873-44a9-87e6-d4eb56148449")]
struct Protocol {
    register: unsafe extern "efiapi" fn(
        u64,
        u64,
        *const Guid,
        *const FfiDevicePath,
        *mut *mut FfiDevicePath,
    ) -> Status,
    unregister: unsafe extern "efiapi" fn(*const FfiDevicePath) -> Status,
}
const VIRTUAL_DISK: Guid = guid!("77ab535a-45fc-624b-5560-f7b281d1f96e");
pub struct RamDisk<'a> {
    // Abandonment retains the complete graph, without firmware calls. Only
    // confirmed unregister permits disposal; close failure returns this owner.
    volume: ManuallyDrop<BootVolume<'a>>,
    protocol: ManuallyDrop<ScopedProtocol<Protocol>>,
    path: *mut FfiDevicePath,
    controller: Option<Handle>,
    closing: bool,
}
impl<'a> RamDisk<'a> {
    pub fn register(mut volume: BootVolume<'a>) -> Result<Self, Status> {
        let handle = boot::get_handle_for_protocol::<Protocol>().map_err(|e| e.status())?;
        let protocol = boot::open_protocol_exclusive::<Protocol>(handle).map_err(|e| e.status())?;
        let mut path = ptr::null_mut();
        let bytes = volume.firmware_buffer();
        // SAFETY: this is the specified UEFI RAM Disk ABI. Backing is exclusive,
        // nonempty and stable. No Rust slice into it survives registration.
        // Firmware owns the returned path until successful unregister.
        let status = unsafe {
            (protocol.register)(
                bytes.as_mut_ptr() as u64,
                bytes.len() as u64,
                &VIRTUAL_DISK,
                ptr::null(),
                &mut path,
            )
        };
        status.to_result().map_err(|e| e.status())?;
        let owner = Self {
            volume: ManuallyDrop::new(volume),
            protocol: ManuallyDrop::new(protocol),
            path,
            controller: None,
            closing: false,
        };
        if path.is_null() {
            // Success with a missing receipt is uncertain publication. Retain
            // everything and terminate in this frame, including the boot fence.
            let _retained = owner;
            crate::firmware::stop("RamDisk missing registration receipt");
        }
        Ok(owner)
    }

    pub fn path(&self) -> &DevicePath {
        // SAFETY: firmware returned a complete path and this owner has not
        // unregistered it. The borrow cannot escape successful consuming close.
        unsafe { DevicePath::from_ffi_ptr(self.path) }
    }

    pub fn connect(&mut self) -> Result<(), Status> {
        let handle =
            boot::locate_device_path::<BlockIO>(&mut self.path()).map_err(|e| e.status())?;
        self.controller = Some(handle);
        let connected = boot::connect_controller(handle, &[], None, true);
        if let Err(error) = &connected
            && error.status() != Status::NOT_FOUND
        {
            return Err(error.status());
        }
        // A driver already connected by Register can leave ConnectController
        // with NOT_FOUND. Observe the actual filesystem instead of treating the
        // connection status as readiness or retrying controller setup.
        match boot::locate_device_path::<SimpleFileSystem>(&mut self.path()) {
            Ok(_) => Ok(()),
            Err(error) => Err(connected.err().map_or(error.status(), |e| e.status())),
        }
    }

    #[allow(clippy::result_large_err)]
    pub fn close(mut self) -> Result<(), (Status, Self)> {
        if self.closing {
            return Err((Status::ABORTED, self));
        }
        self.closing = true;
        let Some(controller) = self.controller else {
            return Err((Status::NOT_READY, self));
        };
        // Prepare the exact path copy before any teardown. Unregister owns and
        // frees the original, so postcondition queries cannot borrow that path.
        let path = self.path().as_bytes();
        let mut path_copy = [0u8; 42];
        if path.len() != path_copy.len() {
            return Err((Status::BAD_BUFFER_SIZE, self));
        }
        path_copy.copy_from_slice(path);
        if let Err(error) = boot::disconnect_controller(controller, None, None) {
            return Err((error.status(), self));
        }
        // SAFETY: exact still-live registration receipt, after driver detach.
        // This attempt cannot be replayed, including after an error return.
        let status = unsafe { (self.protocol.unregister)(self.path) };
        if status.is_error() {
            return Err((status, self));
        }
        // SAFETY: copied complete RAM-disk path (one 38-byte node plus end).
        let saved = unsafe { DevicePath::from_ffi_ptr(path_copy.as_ptr().cast()) };
        // Some firmware unregister implementations ignore uninstall status.
        // Require independent absence before releasing any backing.
        let absence = [
            boot::locate_device_path::<BlockIO>(&mut &*saved),
            boot::locate_device_path::<SimpleFileSystem>(&mut &*saved),
        ];
        for result in absence {
            match result {
                Err(error) if error.status() == Status::NOT_FOUND => (),
                Err(error) => return Err((error.status(), self)),
                Ok(_) => return Err((Status::ACCESS_DENIED, self)),
            }
        }
        // SAFETY: firmware confirmed removal of the device and its references.
        // Fields use ManuallyDrop, and there is no fallible work after release.
        unsafe {
            ManuallyDrop::drop(&mut self.volume);
            ManuallyDrop::drop(&mut self.protocol);
        }
        Ok(())
    }
}
// Check the protocol's two-function layout on both supported UEFI targets.
const _: () = assert!(size_of::<Protocol>() == 2 * size_of::<*const c_void>());
