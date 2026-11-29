/* SPDX-License-Identifier: Apache-2.0 */
#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

#include "knytos.h"
#include "ethr_diagnostics.h"

/* No stdio, allocation, strerror storage or shared formatter state on a
 * terminal path. Keep one bounded write, including its terminating newline.
 * The runtime console still serializes output; this is not an IRQ/signal
 * handler or a reentrant console implementation. */
struct report {
    char bytes[240];
    size_t length;
};

static void put(struct report *report, char byte)
{
    if (report->length < sizeof(report->bytes) - 1)
        report->bytes[report->length++] = byte;
}

static void text(struct report *report, const char *string, size_t limit)
{
    if (!string) string = "(null)";
    size_t index = 0;
    for (; index < limit && string[index]; ++index) {
        unsigned char byte = (unsigned char)string[index];
        put(report, byte < 32 || byte == 127 ? '?' : (char)byte);
    }
    /* Reaching the field limit never requires scanning the remaining input. */
    if (index == limit) {
        put(report, '.');
        put(report, '.');
        put(report, '.');
    }
}

static void unsigned_number(struct report *report, uintmax_t magnitude)
{
    char reversed[sizeof(magnitude) * CHAR_BIT];
    size_t length = 0;
    do {
        reversed[length++] = (char)('0' + magnitude % 10);
        magnitude /= 10;
    } while (magnitude);
    while (length) put(report, reversed[--length]);
}

static void number(struct report *report, int value)
{
    unsigned magnitude = (unsigned)value;
    if (value < 0) {
        put(report, '-');
        magnitude = 0u - magnitude; /* Defined even for INT_MIN. */
    }
    unsigned_number(report, magnitude);
}

static void location(struct report *report, const char *file, int line, const char *function)
{
    text(report, " file=", 16);
    text(report, file, 48);
    text(report, " line=", 16);
    number(report, line);
    text(report, " function=", 16);
    text(report, function, 40);
}

static _Noreturn void terminate(struct report *report)
{
    report->bytes[report->length++] = '\n';
    /* A failed diagnostic must still take the terminal path. Abort owns
     * domain termination; it does not run C finalizers or worker teardown. */
    (void)knytos_console_write(report->bytes, report->length);
    abort();
}

_Noreturn void ethr_assert_failed(const char *file, int line,
                                 const char *function, const char *expression)
{
    struct report report = {0};
    text(&report, "[erts] assertion failed", 32);
    location(&report, file, line, function);
    text(&report, " expression=", 16);
    text(&report, expression, 64);
    terminate(&report);
}

_Noreturn void ethr_fatal_error__(const char *file, int line, const char *function, int error)
{
    struct report report = {0};
    text(&report, "[erts] fatal error", 32);
    location(&report, file, line, function);
    text(&report, " error=", 16);
    number(&report, error);
    terminate(&report);
}

_Noreturn void knytos_erts_alloc_fatal(int error, int operation, uint32_t type, size_t size)
{
    /* Numeric context remains valid before allocator tables, atoms, stdio or
     * thread progress initialize, and for corrupt/out-of-range type numbers.
     * Keep existing owners intact until domain abort; never invoke cleanup. */
    struct report report = {0};
    text(&report, "[erts] allocation fatal error=", 32);
    number(&report, error);
    text(&report, " operation=", 16);
    number(&report, operation);
    text(&report, " type=", 16);
    unsigned_number(&report, type);
    text(&report, " size=", 16);
    unsigned_number(&report, size);
    terminate(&report);
}

static void time_number(struct report *report, int64_t value)
{
    uint64_t magnitude = (uint64_t)value;
    if (value < 0) {
        put(report, '-');
        magnitude = UINT64_C(0) - magnitude; /* Defined even for INT64_MIN. */
    }
    unsigned_number(report, magnitude);
}

_Noreturn void knytos_erts_monotonic_fatal(int os_time, int64_t previous, int64_t current)
{
    /* The time supervisor may discover regression before emulator shutdown
     * is available. Preserve both complete values and every existing owner. */
    struct report report = {0};
    text(&report, "[erts] monotonic time stepped backwards source=", 64);
    text(&report, os_time ? "os" : "runtime", 16);
    text(&report, " previous=", 16);
    time_number(&report, previous);
    text(&report, " current=", 16);
    time_number(&report, current);
    terminate(&report);
}

static void exit_message(struct report *report, const char *format, va_list arguments)
{
    /* Bootstrap diagnostics support only this explicit, type-safe grammar.
     * Never enter stdio, common term formatting or an allocator on exit.
     * Unknown conversions stop before consuming their unknown argument type. */
    if (!format) { text(report, "(null)", 16); return; }
    size_t index = 0;
    while (index < 160 && format[index] && report->length < sizeof(report->bytes) - 4) {
        unsigned char byte = (unsigned char)format[index++];
        if (byte != '%') {
            put(report, byte < 32 || byte == 127 ? '?' : (char)byte);
            continue;
        }
        if (index == 160 || !format[index]) {
            text(report, "[incomplete format]", 32);
            return;
        }
        byte = (unsigned char)format[index++];
        switch (byte) {
        case '%': put(report, '%'); break;
        case 's': text(report, va_arg(arguments, const char *), 48); break;
        case 'd': number(report, va_arg(arguments, int)); break;
        case 'u': unsigned_number(report, va_arg(arguments, unsigned)); break;
        default:
            text(report, "[unsupported %", 32);
            put(report, byte < 32 || byte == 127 ? '?' : (char)byte);
            put(report, ']');
            return;
        }
    }
    if (index == 160 || format[index]) text(report, "...", 4);
}

_Noreturn void knytos_erts_exit_fatal(int code, int flush, int initialized,
                                   const char *format, va_list arguments)
{
    /* Every native ERTS exit request is terminal domain abort in this profile,
     * including zero status and flush requests. This is not coordinated halt,
     * crash-dump generation, C finalization or permission to release borrows. */
    struct report report = {0};
    text(&report, "[erts] terminal exit code=", 32);
    number(&report, code);
    text(&report, " flush=", 16);
    number(&report, flush);
    text(&report, " initialized=", 16);
    number(&report, initialized);
    text(&report, " message=", 16);
    exit_message(&report, format, arguments);
    terminate(&report);
}
