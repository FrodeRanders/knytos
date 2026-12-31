DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Alias (LNKA, LNKB)
Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })

Name (_PRT, Package () { Package () { 0xFFFF, 0, LNKB, 0 } })
}
}
}
}
