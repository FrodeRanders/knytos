//! Complete, allocation-free `_PRT` descriptions from a copied AML value view.
//!
//! This decodes no AML bytecode and grants no IRQ or namespace authority. The
//! adapter must retain the entire input observation during this call, including
//! the name-path tag and actual originating scope. Native engine integration,
//! namespace resolution, `_PIC` and topology/controller admission remain gated.

use super::resources::{
    Interrupt,
    Resource,
    Resources,
};

#[path = "routing/name.rs"]
mod name;
#[cfg(test)]
#[path = "routing/tests.rs"]
mod tests;
pub use name::{
    NamePath,
    Prefix,
};

pub const MAX_ROUTES: usize = 128;
pub const MAX_NAME_BYTES: usize = 64;
pub const MAX_PARENT_PREFIXES: usize = 8;
pub const MAX_TOTAL_NAME_BYTES: usize = 4096;

/// A borrowed view of the complete copied observation, without engine pointers.
/// Strings include their final NUL. Adapters must preserve the engine's tag;
/// neither a textual resemblance nor a caller name creates a namespace reference.
#[derive(Clone, Copy, Debug)]
pub enum Value<'a> {
    Integer(u64),
    String {
        bytes: &'a [u8],
        namepath: bool,
    },
    Buffer(&'a [u8]),
    Package(&'a [Value<'a>]),
    Unsupported,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ErrorKind {
    Capacity,
    PackageShape,
    FieldType,
    Address,
    Pin,
    Source,
    SourceIndex,
    NamePath,
    Scope,
    Duplicate,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Error {
    /// None identifies rejection of the root package or originating scope.
    pub row: Option<usize>,
    pub kind: ErrorKind,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pin {
    IntA,
    IntB,
    IntC,
    IntD,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Source {
    Direct {
        gsi: u32,
    },
    Link {
        path: NamePath,
        descriptor_index: u32,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SelectionError {
    NotLink,
    MissingDescriptor,
    NotInterrupt,
}

impl Source {
    /// Select only the descriptor ordinal in a supplied complete `_CRS` owner.
    /// This does not resolve/authenticate the link, infer ISA-to-GSI mappings or
    /// establish that the resources belong to it. That needs namespace context.
    pub fn select_link_descriptor(
        &self,
        resources: &Resources,
    ) -> Result<Interrupt, SelectionError> {
        let Self::Link {
            descriptor_index,
            ..
        } = self
        else {
            return Err(SelectionError::NotLink);
        };
        match resources.descriptor(*descriptor_index) {
            Some(Resource::Interrupt(interrupt)) => Ok(*interrupt),
            Some(_) => Err(SelectionError::NotInterrupt),
            None => Err(SelectionError::MissingDescriptor),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
/// A device/pin description covering all functions of the device.
pub struct Route {
    pub device: u8,
    /// ACPI's zero-based pin, not the one-based PCI configuration encoding.
    pub pin: Pin,
    pub source: Source,
}

/// Returned only after every row succeeds. No borrowed input escapes.
#[derive(Debug, PartialEq, Eq)]
pub struct RoutingTable {
    scope: NamePath,
    entries: [Option<Route>; MAX_ROUTES],
    len: usize,
}

impl RoutingTable {
    pub fn scope(&self) -> &NamePath {
        &self.scope
    }

    pub fn iter(&self) -> impl Iterator<Item = &Route> {
        self.entries[..self.len].iter().flatten()
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    fn push(&mut self, route: Route) -> Result<(), ErrorKind> {
        if self.iter().any(|old| old.device == route.device && old.pin == route.pin) {
            // Even identical repeats reject; there is no first/last-wins policy.
            return Err(ErrorKind::Duplicate);
        }
        self.entries[self.len] = Some(route);
        self.len += 1;
        Ok(())
    }
}

fn row(value: &Value<'_>, scope: &NamePath) -> Result<Route, ErrorKind> {
    let Value::Package(fields) = value else {
        return Err(ErrorKind::PackageShape);
    };
    if fields.len() != 4 {
        return Err(ErrorKind::PackageShape);
    }
    let Value::Integer(address) = fields[0] else {
        return Err(ErrorKind::FieldType);
    };
    // ACPI 6.6 section 6.2.13 requires all functions, not a specific function.
    if address > u64::from(u32::MAX) || address & 0xffff != 0xffff || address >> 16 > 31 {
        return Err(ErrorKind::Address);
    }
    let Value::Integer(pin) = fields[1] else {
        return Err(ErrorKind::FieldType);
    };
    let pin = match pin {
        0 => Pin::IntA,
        1 => Pin::IntB,
        2 => Pin::IntC,
        3 => Pin::IntD,
        _ => return Err(ErrorKind::Pin),
    };
    let Value::Integer(index) = fields[3] else {
        return Err(ErrorKind::FieldType);
    };
    let index = u32::try_from(index).map_err(|_| ErrorKind::SourceIndex)?;
    let source = match fields[2] {
        Value::Integer(0) => Source::Direct {
            gsi: index,
        },
        Value::String {
            bytes,
            namepath: true,
        } => {
            let path = NamePath::parse(bytes, false)?;
            if let Prefix::Relative {
                parents,
            } = path.prefix()
                && parents > scope.segment_count()
            {
                return Err(ErrorKind::Scope);
            }
            Source::Link {
                path,
                descriptor_index: index,
            }
        }
        _ => return Err(ErrorKind::Source),
    };
    Ok(Route {
        device: (address >> 16) as u8,
        pin,
        source,
    })
}

/// `scope` is the canonical absolute, NUL-terminated scope of this `_PRT`.
/// Its provenance must come from the evaluation owner before native admission.
/// Link paths remain unresolved and direct GSIs have no inferred electrical flags.
pub fn parse(value: &Value<'_>, scope: &[u8]) -> Result<RoutingTable, Error> {
    let root_error = |kind| Error {
        row: None,
        kind,
    };
    let scope = NamePath::parse(scope, true).map_err(root_error)?;
    if scope.prefix() != Prefix::Absolute {
        return Err(root_error(ErrorKind::Scope));
    }
    let Value::Package(rows) = value else {
        return Err(root_error(ErrorKind::PackageShape));
    };
    if rows.len() > MAX_ROUTES {
        return Err(root_error(ErrorKind::Capacity));
    }
    let mut result = RoutingTable {
        scope,
        entries: [None; MAX_ROUTES],
        len: 0,
    };
    let mut name_bytes = 0;
    for (index, value) in rows.iter().enumerate() {
        let error = |kind| Error {
            row: Some(index),
            kind,
        };
        let route = row(value, &result.scope).map_err(error)?;
        if let Source::Link {
            path,
            ..
        } = route.source
        {
            name_bytes += path.as_bytes().len();
            if name_bytes > MAX_TOTAL_NAME_BYTES {
                return Err(error(ErrorKind::Capacity));
            }
        }
        result.push(route).map_err(error)?;
    }
    Ok(result)
}
