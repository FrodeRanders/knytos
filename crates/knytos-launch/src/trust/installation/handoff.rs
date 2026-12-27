//! Bounded Limine module grammar for an authenticated captured boot volume.
//! Parsing these public bytes supplies no platform authentication or custody.
//! The boot adapter must establish their origin and hold the installation fence.
use super::{
    BootArtifacts,
    Record,
};

pub const RECORD: &str = "knytos.installation";
pub const LOADER: &str = "knytos.loader";
pub const CONFIGURATION: &str = "knytos.configuration";
pub const MANAGEMENT: &str = "knytos.management";
pub const MAX_MODULES: usize = 4;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Count,
    UnknownModule,
    DuplicateModule,
    MissingModule,
    Size,
}

pub struct Modules<'a> {
    pub record: &'a Record,
    loader: &'a [u8],
    configuration: &'a [u8],
    management: Option<&'a [u8]>,
}
impl<'a> Modules<'a> {
    pub fn parse(modules: impl IntoIterator<Item = (&'a str, &'a [u8])>) -> Result<Self, Error> {
        let mut record = None;
        let mut loader = None;
        let mut configuration = None;
        let mut management = None;
        for (index, (name, bytes)) in modules.into_iter().enumerate() {
            if index >= MAX_MODULES {
                return Err(Error::Count);
            }
            let (slot, maximum) = match name {
                RECORD => (&mut record, super::ENCODED_LEN),
                LOADER => (&mut loader, 8 * 1024 * 1024),
                CONFIGURATION => (&mut configuration, 64 * 1024),
                MANAGEMENT => (&mut management, 128 * 1024),
                _ => return Err(Error::UnknownModule),
            };
            if slot.is_some() {
                return Err(Error::DuplicateModule);
            }
            if bytes.is_empty() || bytes.len() > maximum {
                return Err(Error::Size);
            }
            *slot = Some(bytes);
        }
        Ok(Self {
            record: record.ok_or(Error::MissingModule)?.try_into().map_err(|_| Error::Size)?,
            loader: loader.ok_or(Error::MissingModule)?,
            configuration: configuration.ok_or(Error::MissingModule)?,
            management,
        })
    }

    pub fn artifacts(&self, kernel: &'a [u8]) -> Result<BootArtifacts<'a>, Error> {
        if kernel.is_empty() || kernel.len() > 64 * 1024 * 1024 {
            return Err(Error::Size);
        }
        Ok(BootArtifacts {
            loader: self.loader,
            configuration: self.configuration,
            kernel,
            management: self.management,
        })
    }
}
