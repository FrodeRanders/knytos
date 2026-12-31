DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Device (D000) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D001) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D002) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D003) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D004) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D005) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D006) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) Device (D007) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } })  } } } } } } } }
Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })

Name (_PRT, Package () { Package () { 0xFFFF, 0, \_SB.D000.D001.D002, 0 }, Package () { 0xFFFF, 1, \_SB.D000.D001.D002.D003.D004.D005.D006.D007, 0 } })
}
}
}
}
