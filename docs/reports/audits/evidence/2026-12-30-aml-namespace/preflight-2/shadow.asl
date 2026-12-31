DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }

Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })
Device (LNKA) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 36 } }) }
Name (_PRT, Package () { Package () { 0xFFFF, 0, LNKA, 0 } })
}
}
}
}
