DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Device (L000) { Name (_HID, "PNP0C0F") Name (_CRS, Buffer (1000) {}) }
Device (L001) { Name (_HID, "PNP0C0F") Name (_CRS, Buffer (1000) {}) }
Device (L002) { Name (_HID, "PNP0C0F") Name (_CRS, Buffer (1000) {}) }
Device (L003) { Name (_HID, "PNP0C0F") Name (_CRS, Buffer (1000) {}) }
Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })

Name (_PRT, Package () { Package () { 65535, 0, \_SB.L000, 0 }, Package () { 65535, 1, \_SB.L001, 0 }, Package () { 65535, 2, \_SB.L002, 0 }, Package () { 65535, 3, \_SB.L003, 0 } })
}
}
}
}
