"""Ordered native recipient evidence; observation alone grants no release."""
import re
CASES = {'release-valid': 'success', 'release-other-guard': 'Release(State(TpmResponse(452)))', 'release-signature': 'Release(Signature)', 'release-missing': 'Files(NOT_FOUND)', 'release-missing-object': 'Release(State(TpmResponse(395)))', 'release-management-change': 'Release(State(TpmResponse(2461)))', 'release-counter-change': 'Release(State(TpmResponse(2461)))'}
ANSI = re.compile('\\x1b\\[[0-?]*[ -/]*[@-~]')
PCR = 'KNYTOS_BOOT_GUARD pcr4=([0-9a-f]{64}) pcr7=([0-9a-f]{64}) update=([0-9]+)'

def observed(raw, expected):
    text = ANSI.sub('', raw.decode(errors='replace'))

    def line(value):
        return re.search('^' + re.escape(value) + '\\r?\\n', text, re.MULTILINE)
    if 'PANIC' in text or 'panicked' in text or 'Kernel panic:' in text or ('KNYTOS_BOOT_SENTINEL rejected' in text):
        raise RuntimeError('unexpected recipient guest failure')
    authenticated = line('KNYTOS_BOOT_GUARD recipient management authenticated')
    entered = line('KNYTOS_BOOT_SENTINEL entered')
    if expected != 'success' and (authenticated or entered or line('KNYTOS_BOOT_GUARD recipient owners retired') or line('KNYTOS_BOOT_SENTINEL snapshot verified')):
        raise RuntimeError('negative recipient case used released authority')
    if expected == 'success':
        if 'KNYTOS_BOOT_GUARD rejected' in text:
            raise RuntimeError('positive recipient case rejected')
        if not entered:
            return False
        required = ['KNYTOS_BOOT_GUARD public-fixture', 'KNYTOS_BOOT_GUARD fence acquired', 'KNYTOS_BOOT_GUARD selected policy=7', 'KNYTOS_BOOT_GUARD recipient enrollment verified', 'KNYTOS_BOOT_GUARD recipient management authenticated', 'KNYTOS_BOOT_GUARD recipient owners retired', 'KNYTOS_BOOT_SENTINEL snapshot verified', 'KNYTOS_BOOT_SENTINEL entered']
    else:
        stopped = line('KNYTOS_BOOT_GUARD stopped ' + expected)
        if not stopped:
            if re.search('^KNYTOS_BOOT_GUARD stopped .*\\n', text, re.MULTILINE):
                raise RuntimeError('recipient rejected for unexpected reason')
            return False
        required = ['KNYTOS_BOOT_GUARD public-fixture', 'KNYTOS_BOOT_GUARD fence acquired', 'KNYTOS_BOOT_GUARD selected policy=7']
        if expected not in ('Files(NOT_FOUND)', 'Release(Signature)'):
            required.append('KNYTOS_BOOT_GUARD recipient enrollment verified')
            code = {'Release(State(TpmResponse(452)))': '17f', 'Release(State(TpmResponse(395)))': '173', 'Release(State(TpmResponse(2461)))': '15e'}[expected]
            required.append('KNYTOS_BOOT_GUARD recipient rejected command=0x' + code)
        required += ['KNYTOS_BOOT_GUARD rejected ' + expected, 'KNYTOS_BOOT_GUARD stopped ' + expected]
    matches = [line(value) for value in required]
    if not all(matches):
        raise RuntimeError('recipient result lacks complete prerequisites')
    positions = [value.start() for value in matches]
    pcr = re.search('^' + PCR + '\\r?\\n', text, re.MULTILINE)
    if positions != sorted(positions) or not pcr or (not positions[1] < pcr.start() < positions[2]):
        raise RuntimeError('recipient authority ordering is invalid')
    return True
