DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Device (L000) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Device (L001) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 36 } }) }
Device (L002) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 37 } }) }
Device (L003) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 38 } }) }
Device (L004) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 39 } }) }
Device (L005) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } }) }
Device (L006) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 41 } }) }
Device (L007) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 42 } }) }
Device (L008) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 43 } }) }
Device (L009) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 44 } }) }
Device (L010) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 45 } }) }
Device (L011) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 46 } }) }
Device (L012) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 47 } }) }
Device (L013) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 48 } }) }
Device (L014) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 49 } }) }
Device (L015) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 50 } }) }
Device (L016) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 51 } }) }
Device (L017) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 52 } }) }
Device (L018) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 53 } }) }
Device (L019) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 54 } }) }
Device (L020) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 55 } }) }
Device (L021) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 56 } }) }
Device (L022) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 57 } }) }
Device (L023) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 58 } }) }
Device (L024) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 59 } }) }
Device (L025) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 60 } }) }
Device (L026) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 61 } }) }
Device (L027) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 62 } }) }
Device (L028) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 63 } }) }
Device (L029) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 64 } }) }
Device (L030) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 65 } }) }
Device (L031) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 66 } }) }
Device (L032) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 67 } }) }
Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })

Name (_PRT, Package () { Package () { 65535, 0, \_SB.L000, 0 }, Package () { 65535, 1, \_SB.L001, 0 }, Package () { 65535, 2, \_SB.L002, 0 }, Package () { 65535, 3, \_SB.L003, 0 }, Package () { 131071, 0, \_SB.L004, 0 }, Package () { 131071, 1, \_SB.L005, 0 }, Package () { 131071, 2, \_SB.L006, 0 }, Package () { 131071, 3, \_SB.L007, 0 }, Package () { 196607, 0, \_SB.L008, 0 }, Package () { 196607, 1, \_SB.L009, 0 }, Package () { 196607, 2, \_SB.L010, 0 }, Package () { 196607, 3, \_SB.L011, 0 }, Package () { 262143, 0, \_SB.L012, 0 }, Package () { 262143, 1, \_SB.L013, 0 }, Package () { 262143, 2, \_SB.L014, 0 }, Package () { 262143, 3, \_SB.L015, 0 }, Package () { 327679, 0, \_SB.L016, 0 }, Package () { 327679, 1, \_SB.L017, 0 }, Package () { 327679, 2, \_SB.L018, 0 }, Package () { 327679, 3, \_SB.L019, 0 }, Package () { 393215, 0, \_SB.L020, 0 }, Package () { 393215, 1, \_SB.L021, 0 }, Package () { 393215, 2, \_SB.L022, 0 }, Package () { 393215, 3, \_SB.L023, 0 }, Package () { 458751, 0, \_SB.L024, 0 }, Package () { 458751, 1, \_SB.L025, 0 }, Package () { 458751, 2, \_SB.L026, 0 }, Package () { 458751, 3, \_SB.L027, 0 }, Package () { 524287, 0, \_SB.L028, 0 }, Package () { 524287, 1, \_SB.L029, 0 }, Package () { 524287, 2, \_SB.L030, 0 }, Package () { 524287, 3, \_SB.L031, 0 }, Package () { 589823, 0, \_SB.L032, 0 } })
}
}
}
}
