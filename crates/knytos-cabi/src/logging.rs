//! Borrowed structured log input. The console syscall retains its own identity.
use knytos_rt::log::{
    Level,
    LogId,
};

pub(crate) const MAX_MESSAGE: usize = 4096;

pub(crate) fn parse<'a>(
    level: u32,
    id: &'a [u8],
    body: &'a [u8],
) -> Option<(Level, LogId<'a>, &'a str)> {
    let level = match level {
        1 => Level::Trace,
        2 => Level::Debug,
        3 => Level::Info,
        4 => Level::Warn,
        5 => Level::Error,
        6 => Level::Fatal,
        _ => return None,
    };
    if body.len() > MAX_MESSAGE {
        return None;
    }
    let id = LogId::new(core::str::from_utf8(id).ok()?)?;
    let body = core::str::from_utf8(body).ok()?;
    if body.chars().any(|ch| ch.is_control() || matches!(ch, '\u{2028}' | '\u{2029}')) {
        return None;
    }
    Some((level, id, body))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_each_level_and_borrowed_utf8() {
        for (number, level) in [
            (1, Level::Trace),
            (2, Level::Debug),
            (3, Level::Info),
            (4, Level::Warn),
            (5, Level::Error),
            (6, Level::Fatal),
        ] {
            let (actual, id, body) =
                parse(number, b"erts.io.registry", "ångström 🦀".as_bytes()).unwrap();
            assert_eq!(actual, level);
            assert_eq!(id.as_str(), "erts.io.registry");
            assert_eq!(body, "ångström 🦀");
        }
        assert!(parse(3, b"empty", b"").is_some());
    }

    #[test]
    fn rejects_unknown_levels_ids_invalid_utf8_and_record_separators() {
        for level in [0, 7, u32::MAX] {
            assert!(parse(level, b"valid", b"body").is_none());
        }
        for id in [&b""[..], b"bad]", b"../bad", b"bad id", b"\xff"] {
            assert!(parse(3, id, b"body").is_none());
        }
        for body in [
            &b"bad\nrecord"[..],
            b"bad\rrecord",
            b"\0",
            b"\xff",
            "bad\u{2028}record".as_bytes(),
            "bad\u{2029}record".as_bytes(),
        ] {
            assert!(parse(3, b"valid", body).is_none());
        }
        assert!(parse(3, b"valid", &[b'a'; MAX_MESSAGE]).is_some());
        assert!(parse(3, b"valid", &[b'a'; MAX_MESSAGE + 1]).is_none());
    }
}
