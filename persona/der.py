"""Just enough DER/TLV reading for passport chip files."""


def read(data: bytes, offset: int = 0):
    """Return (tag, value, end) of the item starting at offset."""
    try:
        start = offset
        tag = data[offset]
        offset += 1
        if tag & 0x1F == 0x1F:  # two-byte tag, such as 5F1F
            tag = tag << 8 | data[offset]
            offset += 1
        length = data[offset]
        offset += 1
        if length & 0x80:
            count = length & 0x7F
            if not 0 < count <= 3:
                raise ValueError
            length = int.from_bytes(data[offset:offset + count], "big")
            offset += count
        end = offset + length
        if end > len(data) or end <= start:
            raise ValueError
    except (IndexError, ValueError):
        raise ValueError("damaged chip data") from None
    return tag, data[offset:end], end


def items(data: bytes) -> list:
    """Split a value into its (tag, value) children."""
    found, offset = [], 0
    while offset < len(data):
        tag, value, offset = read(data, offset)
        found.append((tag, value))
    return found


def value(data: bytes, expected: int) -> bytes:
    tag, content, _ = read(data)
    if tag != expected:
        raise ValueError("unexpected chip data")
    return content
