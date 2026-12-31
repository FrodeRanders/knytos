DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NSBOUND", 1) {

Scope (\_SB) {
Device (LNKA) { Name (_HID, EisaId ("PNP0C0F")) Name (_STA, 15) Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) }
Device (B000) { Name (_HID, "KNY0001") Device (L000) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 35 } }) } }
Device (B001) { Name (_HID, "KNY0001") Device (L001) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 36 } }) } }
Device (B002) { Name (_HID, "KNY0001") Device (L002) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 37 } }) } }
Device (B003) { Name (_HID, "KNY0001") Device (L003) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 38 } }) } }
Device (B004) { Name (_HID, "KNY0001") Device (L004) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 39 } }) } }
Device (B005) { Name (_HID, "KNY0001") Device (L005) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } }) } }
Device (B006) { Name (_HID, "KNY0001") Device (L006) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 41 } }) } }
Device (B007) { Name (_HID, "KNY0001") Device (L007) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 42 } }) } }
Device (B008) { Name (_HID, "KNY0001") Device (L008) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 43 } }) } }
Device (B009) { Name (_HID, "KNY0001") Device (L009) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 44 } }) } }
Device (B010) { Name (_HID, "KNY0001") Device (L010) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 45 } }) } }
Device (B011) { Name (_HID, "KNY0001") Device (L011) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 46 } }) } }
Device (B012) { Name (_HID, "KNY0001") Device (L012) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 47 } }) } }
Device (B013) { Name (_HID, "KNY0001") Device (L013) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 48 } }) } }
Device (B014) { Name (_HID, "KNY0001") Device (L014) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 49 } }) } }
Device (B015) { Name (_HID, "KNY0001") Device (L015) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 50 } }) } }
Device (B016) { Name (_HID, "KNY0001") Device (L016) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 51 } }) } }
Device (B017) { Name (_HID, "KNY0001") Device (L017) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 52 } }) } }
Device (B018) { Name (_HID, "KNY0001") Device (L018) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 53 } }) } }
Device (B019) { Name (_HID, "KNY0001") Device (L019) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 54 } }) } }
Device (B020) { Name (_HID, "KNY0001") Device (L020) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 55 } }) } }
Device (B021) { Name (_HID, "KNY0001") Device (L021) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 56 } }) } }
Device (B022) { Name (_HID, "KNY0001") Device (L022) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 57 } }) } }
Device (B023) { Name (_HID, "KNY0001") Device (L023) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 58 } }) } }
Device (B024) { Name (_HID, "KNY0001") Device (L024) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 59 } }) } }
Device (B025) { Name (_HID, "KNY0001") Device (L025) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 60 } }) } }
Device (B026) { Name (_HID, "KNY0001") Device (L026) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 61 } }) } }
Device (B027) { Name (_HID, "KNY0001") Device (L027) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 62 } }) } }
Device (B028) { Name (_HID, "KNY0001") Device (L028) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 63 } }) } }
Device (B029) { Name (_HID, "KNY0001") Device (L029) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 64 } }) } }
Device (B030) { Name (_HID, "KNY0001") Device (L030) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 65 } }) } }
Device (B031) { Name (_HID, "KNY0001") Device (L031) { Name (_HID, "PNP0C0F") Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 66 } }) } }
Device (PAR0) { Name (_HID, "KNY0001") Name (_STA, 15)
Device (PCI0) {
Name (_HID, EisaId ("PNP0A08"))
Name (_CRS, ResourceTemplate () { Interrupt (ResourceConsumer, Level, ActiveLow, Shared) { 40 } })

Name (_PRT, Package () { Package () { 65535, 0, \_SB.B000.L000, 0 }, Package () { 65535, 1, \_SB.B001.L001, 0 }, Package () { 65535, 2, \_SB.B002.L002, 0 }, Package () { 65535, 3, \_SB.B003.L003, 0 }, Package () { 131071, 0, \_SB.B004.L004, 0 }, Package () { 131071, 1, \_SB.B005.L005, 0 }, Package () { 131071, 2, \_SB.B006.L006, 0 }, Package () { 131071, 3, \_SB.B007.L007, 0 }, Package () { 196607, 0, \_SB.B008.L008, 0 }, Package () { 196607, 1, \_SB.B009.L009, 0 }, Package () { 196607, 2, \_SB.B010.L010, 0 }, Package () { 196607, 3, \_SB.B011.L011, 0 }, Package () { 262143, 0, \_SB.B012.L012, 0 }, Package () { 262143, 1, \_SB.B013.L013, 0 }, Package () { 262143, 2, \_SB.B014.L014, 0 }, Package () { 262143, 3, \_SB.B015.L015, 0 }, Package () { 327679, 0, \_SB.B016.L016, 0 }, Package () { 327679, 1, \_SB.B017.L017, 0 }, Package () { 327679, 2, \_SB.B018.L018, 0 }, Package () { 327679, 3, \_SB.B019.L019, 0 }, Package () { 393215, 0, \_SB.B020.L020, 0 }, Package () { 393215, 1, \_SB.B021.L021, 0 }, Package () { 393215, 2, \_SB.B022.L022, 0 }, Package () { 393215, 3, \_SB.B023.L023, 0 }, Package () { 458751, 0, \_SB.B024.L024, 0 }, Package () { 458751, 1, \_SB.B025.L025, 0 }, Package () { 458751, 2, \_SB.B026.L026, 0 }, Package () { 458751, 3, \_SB.B027.L027, 0 }, Package () { 524287, 0, \_SB.B028.L028, 0 }, Package () { 524287, 1, \_SB.B029.L029, 0 }, Package () { 524287, 2, \_SB.B030.L030, 0 }, Package () { 524287, 3, \_SB.B031.L031, 0 } })
}
}
}
}
