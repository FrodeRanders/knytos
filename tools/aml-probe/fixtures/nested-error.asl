DefinitionBlock ("", "DSDT", 2, "KNYTOS", "NESTFAIL", 1)
{
    Name (GOOD, 42)
    Name (BUF0, Buffer (One) { Zero })
    Name (IDX0, 5)
    Method (BAD0, 0, NotSerialized) {
        Return (DerefOf (Index (BUF0, IDX0)))
    }
    BAD0 ()
}
