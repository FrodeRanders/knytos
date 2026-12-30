DefinitionBlock ("", "DSDT", 2, "KNYTOS", "AMLPROBE", 1)
{
    Name (ORDR, Zero)
    Name (INI0, Zero)
    Name (REG0, Zero)
    Method (_REG, 2, NotSerialized) { REG0 = One }
    Scope (\_SB) {
        Device (TPM0) {
            Name (_HID, "MSFT0101")
            Name (_UID, One)
            Method (_INI, 0, NotSerialized) { INI0 = One }
            Method (_STA, 0, NotSerialized) { Return (0x0F) }
            Method (_CRS, 0, NotSerialized) {
                Return (ResourceTemplate () {
                    Memory32Fixed (ReadWrite, 0xFED40000, 0x5000)
                    Interrupt (ResourceConsumer, Level, ActiveLow, Exclusive) { 42 }
                })
            }
        }
    }
    Name (PKG0, Package () { 42, "abc", Buffer (2) { 1, 2 }, Package () { Zero } })
    Method (PACK, 0, NotSerialized) { Return (PKG0) }
    Method (PBYT, 0, NotSerialized) { Return (Package () { Buffer (3000) {}, Buffer (3000) {} }) }
    Method (EMPT, 0, NotSerialized) { Return (Buffer (Zero) {}) }
    Method (MAIN, 0, NotSerialized) { Return (42) }
    Method (LOOP, 0, NotSerialized) { While (One) {} Return (Zero) }
    Method (RECU, 0, NotSerialized) { Return (RECU ()) }
    Method (HUGE, 0, NotSerialized) { Return (Buffer (0x800000) {}) }
    OperationRegion (MEMR, SystemMemory, 0xFED40000, 4)
    Field (MEMR, DWordAcc, NoLock, Preserve) { MEMF, 32 }
    Method (READ, 0, NotSerialized) { Return (MEMF) }
    Method (WRIT, 0, NotSerialized) { MEMF = One Return (One) }
    OperationRegion (PORT, SystemIO, 0x80, 1)
    Field (PORT, ByteAcc, NoLock, Preserve) { IOPF, 8 }
    Method (IOPR, 0, NotSerialized) { Return (IOPF) }
    OperationRegion (TABL, SystemMemory, 0x40000, 4)
    Field (TABL, DWordAcc, NoLock, Preserve) { TABF, 32 }
    Method (ALIA, 0, NotSerialized) { Return (TABF) }
    Device (PCI0) {
        Name (_HID, EisaId ("PNP0A08"))
        Name (_SEG, Zero)
        Name (_BBN, Zero)
        Device (DEV0) {
            Name (_ADR, 0x10000)
            OperationRegion (CONF, PCI_Config, Zero, 4)
            Field (CONF, DWordAcc, NoLock, Preserve) { CFGF, 32 }
            Method (PCIR, 0, NotSerialized) { Return (CFGF) }
        }
    }
    Method (SLEP, 0, NotSerialized) { Sleep (1000) Return (One) }
    Method (STAL, 0, NotSerialized) { Stall (100) Return (One) }
    Method (NOTF, 0, NotSerialized) { Notify (\_SB.TPM0, 0x80) Return (One) }
    Method (DREG, 0, NotSerialized) { DataTableRegion (DTRG, "DSDT", "", "") Return (One) }
    Name (LDBF, Buffer (One) { Zero })
    Method (BLDR, 0, NotSerialized) { Load (LDBF, Local0) Return (One) }
    External (DDBH, UnknownObj)
    Method (UNLD, 0, NotSerialized) { Unload (DDBH) Return (One) }
    Event (EVNT)
    Method (EWT0, 0, NotSerialized) { Wait (EVNT, Zero) Return (One) }
    Method (DLOD, 0, NotSerialized) { Return (LoadTable ("SSDT", "", "", "", "", Zero)) }
}
