//! Host-driven QEMU register qualification. Guest CPUs remain paused; this is
//! neither a native kernel adapter nor a firmware measurement/custody test.
use std::{
    io::{
        BufRead,
        BufReader,
        Write,
    },
    process::{
        Child,
        ChildStdin,
        ChildStdout,
        Command,
        Stdio,
    },
    time::Instant,
};

use knytos_launch::trust::installation::{
    Error,
    tpm2::{
        SubmitCommand,
        fence::PendingFence,
        fifo::{
            Fifo,
            Phase,
            fdt::locality_zero,
        },
        mmio::Registers,
    },
};
struct Qtest {
    _child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
    clock: Instant,
}
impl Qtest {
    fn request(&mut self, command: &str, offset: usize, value: Option<u8>) -> u32 {
        assert!(offset < 4096);
        match value {
            Some(v) => writeln!(self.input, "{command} {offset} {v}"),
            None => writeln!(self.input, "{command} {offset}"),
        }
        .unwrap();
        self.input.flush().unwrap();
        let mut line = String::new();
        assert_ne!(self.output.read_line(&mut line).unwrap(), 0, "qtest peer closed");
        u32::from_str_radix(line.trim().strip_prefix("0x").expect("qtest numeric response"), 16)
            .unwrap()
    }
}
impl Registers for Qtest {
    fn read8(&mut self, o: usize) -> u8 {
        u8::try_from(self.request("readb", o, None)).unwrap()
    }

    fn write8(&mut self, o: usize, v: u8) {
        assert_eq!(self.request("writeb", o, Some(v)), 0);
    }

    fn read32(&mut self, o: usize) -> u32 {
        assert!(o.is_multiple_of(4));
        self.request("readl", o, None)
    }

    fn write32(&mut self, _: usize, _: u32) {
        panic!("FIFO never uses word writes");
    }

    fn ticks(&mut self) -> u64 {
        self.clock.elapsed().as_nanos().try_into().unwrap()
    }

    fn barrier(&mut self) {
        std::sync::atomic::fence(std::sync::atomic::Ordering::SeqCst);
    }
}
#[test]
#[ignore = "requires disposable paused-QEMU/swtpm runner"]
fn real_fifo_device_fence_snapshot_and_pcr() {
    let directory = std::path::PathBuf::from(std::env::var_os("KNYTOS_FIFO_INPUT").unwrap());
    let arm = std::env::var("KNYTOS_FIFO_ARCH").unwrap() == "aarch64";
    let base = if arm {
        locality_zero(&std::fs::read(directory.join("platform.dtb")).unwrap(), u64::MAX).unwrap()
    } else {
        0xfed4_0000
    }; // Explicit x86 QEMU fixture geometry, not kernel discovery.
    let container = std::env::var("KNYTOS_FIFO_CONTAINER").unwrap();
    let mut child = Command::new("docker")
        .args(["exec", "-i", &container, "python3", "/fixture/bridge.py", &base.to_string()])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .spawn()
        .unwrap();
    let input = child.stdin.take().unwrap();
    let output = BufReader::new(child.stdout.take().unwrap());
    let io = Qtest {
        _child: child,
        input,
        output,
        clock: Instant::now(),
    };
    // The runner owns a newly reset device with every guest CPU paused, no
    // firmware and no other register client; setup TPM traffic ended beforehand.
    let mut fifo = unsafe { Fifo::claim_quiescent(io, 1_000_000_000) }
        .unwrap_or_else(|e| panic!("claim {:?} {:?}", e.error(), e.phase()));
    let mut output = [0; 1024];
    assert_eq!(fifo.submit(&[0x80, 1, 0, 0, 0, 12, 0, 0, 1, 0x44, 0, 0], &mut output), Ok(10));
    assert_eq!(&output[..10], &[0x80, 1, 0, 0, 0, 10, 0, 0, 0, 0]);
    assert_eq!(fifo.phase(), Phase::Idle);
    let auth = [55; 32];
    let pending = PendingFence::new(fifo, [0x1500040, 0x1500041, 0x1500042], &auth).unwrap();
    if std::env::var("KNYTOS_FIFO_EXPECT").unwrap() == "wrong-auth" {
        let failure = pending.acquire().err().expect("authorization rejection");
        assert_eq!(failure.error(), Error::TpmResponse(2466));
        assert_eq!(failure.attempted_locks(), 1);
        println!("FIFO QEMU: exact authorization rejection retained attempted lock owner");
        return;
    }
    let mut fence = pending
        .acquire()
        .unwrap_or_else(|e| panic!("fence {:?} attempt {}", e.error(), e.attempted_locks()));
    let snapshot = fence.installed_snapshot().unwrap();
    assert_eq!(snapshot.counter(), 2);
    assert_eq!(&snapshot.record()[..], std::fs::read(directory.join("installation.bin")).unwrap());
    let pcr = fence.pcr_snapshot().unwrap();
    assert_eq!(pcr.pcr4, [0; 32]);
    assert_eq!(pcr.pcr7, [0; 32]);
    println!("FIFO QEMU: exact locked snapshot counter=2 and unmeasured PCRs passed");
}
