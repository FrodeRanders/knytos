//! Launch-owned immutable configuration and CRT-owned C envp storage.
use core::mem::{
    align_of,
    size_of,
};

use knytos_launch::environment::Environment;

fn storage_size(env: Environment<'_>) -> usize {
    (env.len() + 1) * size_of::<*mut u8>()
        + env.entries().map(|entry| entry.key.len() + entry.value.len() + 2).sum::<usize>()
}

/// Storage is exclusively borrowed, pointer-aligned and large enough for the
/// completely validated environment. Its owner must retain it through C exit.
unsafe fn write_envp(env: Environment<'_>, storage: &mut [u8]) -> *mut *mut u8 {
    assert!(storage.len() >= storage_size(env));
    assert!((storage.as_ptr() as usize).is_multiple_of(align_of::<*mut u8>()));
    let base = storage.as_mut_ptr();
    let envp = base.cast::<*mut u8>();
    let mut offset = (env.len() + 1) * size_of::<*mut u8>();
    for (index, entry) in env.entries().enumerate() {
        unsafe {
            envp.add(index).write(base.add(offset));
        }
        storage[offset..offset + entry.key.len()].copy_from_slice(entry.key);
        offset += entry.key.len();
        storage[offset] = b'=';
        offset += 1;
        storage[offset..offset + entry.value.len()].copy_from_slice(entry.value);
        offset += entry.value.len();
        storage[offset] = 0;
        offset += 1;
    }
    unsafe {
        envp.add(env.len()).write(core::ptr::null_mut());
    }
    envp
}

#[cfg(target_os = "none")]
mod native {
    use core::{
        ptr,
        sync::atomic::{
            AtomicPtr,
            AtomicUsize,
            Ordering,
        },
    };

    use knytos_launch::environment::{
        Environment,
        KEY,
    };

    use super::{
        storage_size,
        write_envp,
    };
    use crate::{
        ALLOCATIONS,
        INVALID,
        OK,
        UNAVAILABLE,
    };
    // Non-owning views of the immutable kernel launch page. Publication follows
    // complete validation and fallible envp storage preparation, before ctors.
    static BYTES: AtomicPtr<u8> = AtomicPtr::new(ptr::null_mut());
    static LENGTH: AtomicUsize = AtomicUsize::new(0);
    static COUNT: AtomicUsize = AtomicUsize::new(0);

    pub(crate) fn initialize(
        context: &knytos_rt::Context,
        empty: &mut [*mut u8; 1],
    ) -> Result<*mut *mut u8, i32> {
        let payload = context.manifest_bytes_value(KEY).map_err(|_| INVALID)?;
        let Some(bytes) = payload else {
            return Ok(empty.as_mut_ptr());
        };
        let env = Environment::decode(bytes).map_err(|_| INVALID)?;
        if env.is_empty() {
            return Ok(empty.as_mut_ptr());
        }
        let size = storage_size(env);
        // The existing CRT allocation owner retains this complete block through
        // constructors, main, finalizers and exact worker joins. Normal exit
        // releases it with the other C heap blocks; abort retains the domain.
        let storage = ALLOCATIONS.allocate(size, core::mem::align_of::<*mut u8>());
        if storage.is_null() {
            return Err(UNAVAILABLE);
        }
        // No fallible preparation follows allocation. C receives borrowed
        // pointers into this block and must not free the launch-owned envp.
        let envp = unsafe { write_envp(env, core::slice::from_raw_parts_mut(storage, size)) };
        BYTES.store(bytes.as_ptr().cast_mut(), Ordering::Relaxed);
        LENGTH.store(bytes.len(), Ordering::Relaxed);
        COUNT.store(env.len(), Ordering::Release);
        Ok(envp)
    }

    #[repr(C)]
    pub struct Entry {
        pub key: *const u8,
        pub key_length: usize,
        pub value: *const u8,
        pub value_length: usize,
    }

    #[unsafe(no_mangle)]
    pub extern "C" fn knytos_environment_count() -> u32 {
        COUNT.load(Ordering::Acquire) as u32
    }

    /// Output is a live writable aligned Entry. Data pointers borrow the
    /// original read-only launch page for the domain lifetime, never envp's
    /// writable C copy. Rejection preserves the output.
    #[unsafe(no_mangle)]
    pub unsafe extern "C" fn knytos_environment_entry(index: u32, output: *mut Entry) -> i32 {
        let count = COUNT.load(Ordering::Acquire);
        if output.is_null()
            || !(output as usize).is_multiple_of(core::mem::align_of::<Entry>())
            || index as usize >= count
        {
            return INVALID;
        }
        let bytes = unsafe {
            core::slice::from_raw_parts(
                BYTES.load(Ordering::Relaxed),
                LENGTH.load(Ordering::Relaxed),
            )
        };
        let Ok(env) = Environment::decode(bytes) else {
            return INVALID;
        };
        let Some(entry) = env.entries().nth(index as usize) else {
            return INVALID;
        };
        unsafe {
            output.write(Entry {
                key: entry.key.as_ptr(),
                key_length: entry.key.len(),
                value: entry.value.as_ptr(),
                value_length: entry.value.len(),
            });
        }
        OK
    }
}
#[cfg(target_os = "none")]
pub(crate) use native::initialize;

#[cfg(test)]
mod tests {
    use core::ffi::CStr;

    use super::*;
    #[test]
    fn envp_has_owned_strings_empty_values_and_terminal_null() {
        use knytos_launch::environment::{
            self,
            Entry,
        };
        let entries = [
            Entry {
                key: b"GREETING",
                value: "λ=a".as_bytes(),
            },
            Entry {
                key: b"EMPTY",
                value: b"",
            },
        ];
        let mut encoded = [0; 64];
        let size = environment::encode(&entries, &mut encoded).unwrap();
        let env = Environment::decode(&encoded[..size]).unwrap();
        let mut storage = alloc::vec![0usize;storage_size(env).div_ceil(size_of::<usize>())];
        let bytes = unsafe {
            core::slice::from_raw_parts_mut(
                storage.as_mut_ptr().cast::<u8>(),
                storage.len() * size_of::<usize>(),
            )
        };
        let envp = unsafe { write_envp(env, bytes) };
        unsafe {
            assert_eq!(CStr::from_ptr((*envp).cast()).to_bytes(), "GREETING=λ=a".as_bytes());
            assert_eq!(CStr::from_ptr((*envp.add(1)).cast()).to_bytes(), b"EMPTY=");
            assert!((*envp.add(2)).is_null());
        }
        assert_eq!(
            Environment::decode(&encoded[..size]).unwrap().entries().next().unwrap().key,
            b"GREETING"
        );
    }
}
