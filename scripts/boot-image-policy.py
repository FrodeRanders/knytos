"""Disposable firmware image authorization; never a production variable updater."""
import json
import re
import struct
import uuid

OWNER = "57912751-8c52-4aba-a758-0a53f5c634d7"
DATABASE_GUID = "d719b2cb-3d3a-4596-a3bc-dad00e67656f"
SHA256_GUID = uuid.UUID("c1c41626-504c-4092-aca9-41f936934328").bytes_le


def verified_image_digest(report):
    # osslsigncode computes the PE/COFF Authenticode digest and verifies the
    # signature. The caller must also require its successful exit status.
    current = re.findall(rb"^Current message digest\s+: ([0-9A-Fa-f]{64})\s*$", report, re.MULTILINE)
    calculated = re.findall(rb"^Calculated message digest\s+: ([0-9A-Fa-f]{64})\s*$", report, re.MULTILINE)
    algorithms = re.findall(rb"^Message digest algorithm\s+: (\S+)\s*$", report, re.MULTILINE)
    if len(current) != 1 or len(calculated) != 1 or algorithms != [b"SHA256"] or current[0].lower() != calculated[0].lower():
        raise ValueError("expected one verified SHA-256 Authenticode image digest")
    return calculated[0].decode().lower()


def validate_digests(digests):
    if not 1 <= len(digests) <= 4 or len(set(digests)) != len(digests):
        raise ValueError("expected one to four distinct image identities")
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in digests):
        raise ValueError("invalid SHA-256 image identity")


def database_hashes(data):
    # Bounded EFI_SIGNATURE_LIST framing, not a PE parser or hash implementation.
    if not data or len(data) > 4 * (28 + 48):
        raise ValueError("unexpected image database size")
    hashes = []
    while data:
        if len(data) < 28 or data[:16] != SHA256_GUID:
            raise ValueError("image database contains a non-SHA256 authority")
        size, header, signature = struct.unpack_from("<III", data, 16)
        if header != 0 or signature != 48 or not 76 <= size <= len(data) or (size - 28) % signature:
            raise ValueError("malformed image database")
        for offset in range(28, size, signature):
            if data[offset:offset + 16] != uuid.UUID(OWNER).bytes_le:
                raise ValueError("unexpected image authority owner")
            hashes.append(data[offset + 16:offset + 48].hex())
        data = data[size:]
    validate_digests(hashes)
    return hashes


def validate_enrollment(before, after, digests):
    validate_digests(digests)
    def variables(document):
        result = {}
        for variable in document["variables"]:
            identity = (variable["name"], variable["guid"])
            if identity in result:
                raise ValueError("duplicate firmware variable")
            result[identity] = variable
        return result
    original, enrolled = variables(before), variables(after)
    if original.get(("SecureBootEnable", "f0a30bc7-af08-4556-99c4-001009c93a44"), {}).get("data") != "01":
        raise ValueError("fixture must enable Secure Boot")
    database = ("db", DATABASE_GUID)
    if database not in original or database not in enrolled:
        raise ValueError("missing image database")
    db = enrolled.pop(database)
    original.pop(database)
    if original != enrolled or db["attr"] != 39:
        raise ValueError("image enrollment changed independent platform authority")
    if set(database_hashes(bytes.fromhex(db["data"]))) != set(digests):
        raise ValueError("image database does not match the selected identities")


def enroll(run, fwvars, source, destination, output, digests, log):
    validate_digests(digests)
    # Never publish an unchecked variable image. The temporary directory owns
    # both the complete candidate and the inherited certificate-policy control.
    before_path, after_path = output / "certificate-enrollment.json", output / "image-enrollment.json"
    run([fwvars, "--input", source, "--output-json", before_path], log=log)
    candidate = destination.with_suffix(".candidate.fd")
    command = [fwvars, "--input", source, "--output", candidate, "--delete", "db"]
    for digest in digests:
        command += ["--add-db-hash", OWNER, digest]
    run(command, log=log)
    run([fwvars, "--input", candidate, "--output-json", after_path], log=log)
    validate_enrollment(json.loads(before_path.read_text()), json.loads(after_path.read_text()), digests)
    candidate.replace(destination)
