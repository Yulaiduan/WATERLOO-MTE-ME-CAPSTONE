# B2 · Offline Jetson–STM32 exchange

HORIZON base experiment · 2026-12-27 · Codex for Yulai Duan · based on `f1760fb`

The [Python host](../mock_link.py) sends goals to a [C byte reader](../mock_link.c). C sends status records back to Python. This in-memory exercise uses its own experimental format. It has no UART, motor transport, physical outputs or board timing measurements. Keep it separate from the earlier height-only diagnostic. The formats have different units, echo clocks and session rules. This status message supplies a time reference only. It carries no acknowledgement of command acceptance.

## Integration

Construct one `link = MockLink(boot=1)` per simulated boot alongside [MockDrives](../mock_drives.py), [Operator](../operator_input.py) and [ShadowLoop](../shadow_scheduler.py). Use `link.roundtrip_status` as the status adapter. On each tick pass `link.roundtrip_goal(goal)` to the scheduler. Missing inputs remain absent. Reset all components together with a new nonzero boot ID when simulating a reboot.

For stream tests, split or concatenate the bytes from `encode_goal(goal)` and `link.encode_status(status)`. Exhaust `link.feed_goals(chunk)` or `link.feed_status(chunk, received_ns)` in arrival order before feeding another chunk. Stamp a status with the host receipt time at packet completion. The decoder emits each complete record once. The replay uses at most one goal per tick. A real receiver still needs a reviewed policy for bursts, queue overflow and release priority.

## Experimental v1 format

Both records begin with ASCII `HZ`, version byte 1, one kind byte and one payload-length byte. All multi-byte values are little-endian. The last two bytes hold CRC-16/CCITT-FALSE over version, kind, length and payload. The polynomial is 0x1021, initial value 0xFFFF, no reflection or final XOR. This detects transmission errors and provides no authentication.

| Record | Payload in order | Total |
| --- | --- | --- |
| Goal · kind 1 · 33 payload bytes | Five uint32 fields for boot ID, session, sequence, echoed MCU µs and V4 model ID. One uint8 mode. Three IEEE binary32 values for forward m/s, left-positive yaw rad/s and height offset m. | 40 bytes |
| Status · kind 2 · 12 payload bytes | Three uint32 fields for boot ID, MCU µs and independent status sequence. Host receipt ns never cross the link. | 19 bytes |

- The [C reader](../mock_link.h) keeps a 40-byte window. Python keeps 19 bytes. An incomplete or damaged frame produces no new message. The next byte advances the window until a complete header and checksum match.
- Status numbering begins at 1 and wraps modulo 2³². After the first record, both the status sequence and tick must advance by less than half their range. Gaps are allowed. A duplicate, reversed value or different boot cannot refresh the host's timestamp.
- An intact goal reaches [the controller](../base.c) for validation. A fresh session uses mode 1, neutral axes, sequence 1 and a strictly higher session ID. Mode 2 requires a hold and a higher sequence in the same session. Goal sequence numbers never wrap within a session. Mode 3 releases control. The controller rejects stale echoes over 35 ms and expires the lease at 100 ms. A lost release frame can therefore leave the preceding command active until expiry. Physical stop behaviour remains untested.

## Checks and handoff

Run `python -B test_mock_link.py` from the [app directory](../README.md). All ten [tests](../test_mock_link.py) passed locally, including the host-to-controller exchange, every packet split point, concatenated messages, noise, wrong direction, invalid headers, counter wrap and a reboot mismatch. Each of 472 one-bit changes and 59 single-byte deletions in the two sample packets yielded no damaged message and recovered at the next intact record. During a continuous corruption trial, output expired 100 ms after the last valid hold.

GNU Arm 13.2.1 compiled `mock_link.c` with the [scheduler flags](firmware.md) into a 424-byte text section. The relocatable object still needs `memcpy` and `memmove`. No board image was linked.

Before any bench port, confirm the intended physical connection and available bandwidth, coexistence with diagnostic traffic, reboot identity source, clock units, status rate and acknowledgement requirements. Agree on renewal and stop behaviour with the firmware and drive owners. Keep the legacy stream isolated until a separate migration is reviewed.
