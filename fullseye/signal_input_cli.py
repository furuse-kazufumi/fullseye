"""Command-line access to read-only signal input. / 読み取り専用信号入力の CLI。"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from .signal_input import SignalChannel, SignalInputError, SignalScale, capabilities, open_source


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in signal JSON configuration")
    return result


def _scale(config):
    if not isinstance(config, dict):
        raise ValueError("scale configuration must be an object")
    options = dict(config)
    kind = options.pop("kind", "linear")
    methods = {"linear": SignalScale, "shunt": SignalScale.shunt, "clamp": SignalScale.clamp,
               "current_loop": SignalScale.current_loop}
    if not isinstance(kind, str) or kind not in methods:
        raise ValueError("unknown scale kind")
    return methods[kind](**options)


def _options(path):
    if path is None:
        return {}
    with Path(path).open("rb") as file:
        content = file.read(65537)
    if len(content) > 65536:
        raise ValueError("signal JSON configuration exceeds the size limit")
    options = json.loads(content.decode("utf-8"), object_pairs_hook=_unique)
    if not isinstance(options, dict) or "name" in options or "transport" in options:
        raise ValueError("expected a signal options object with no name or transport keys")
    if "channels" in options:
        if not isinstance(options["channels"], list):
            raise ValueError("channels configuration must be a list")
        channels = []
        for config in options["channels"]:
            if not isinstance(config, dict):
                raise ValueError("channel configuration must be an object")
            fields = dict(config)
            if fields.get("scale") is not None:
                fields["scale"] = _scale(fields["scale"])
            channels.append(SignalChannel(**fields))
        options["channels"] = channels
    if "voltage_scale" in options:
        options["voltage_scale"] = _scale(options["voltage_scale"])
    return options


def _channel(channel):
    return dict(asdict(channel), unit=channel.unit, range=channel.range)


def _print(value):
    print(json.dumps(value, ensure_ascii=True, allow_nan=False), flush=True)


def _block(block):
    result = dict(source=block.source, channels=[_channel(channel) for channel in block.channels],
                rate_hz=block.rate_hz, start_time=block.start_time, clock_source=block.clock_source,
                raw=block.raw.tolist(), values=block.values.tolist(), overrange=block.overrange.tolist(),
                lost_samples=block.lost_samples, dropped_samples=block.dropped_samples,
                disconnected=block.disconnected, detail=block.detail)
    for field in ("clock_error_s", "nominal_rate_hz"):
        if (value := getattr(block, field, None)) is not None:
            result[field] = value
    return result


def main(argv=None):
    """Print the catalogue, channel metadata or JSON Lines blocks. / 名簿、列情報、ブロックを出力する。"""
    parser = argparse.ArgumentParser(description="Read signal input and print JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog", help="List adapters without probing hardware")
    channels = sub.add_parser("channels", help="List channels or registered CONTEC board names")
    read = sub.add_parser("read", help="Read one block or a time-limited stream")
    for command in (channels, read):
        command.add_argument("source", help="Source name from the catalogue")
        command.add_argument("--config", help="Path to a JSON object of source options")
    read.add_argument("--timeout", type=float, default=1.0, help="Maximum wait per block in seconds")
    read.add_argument("--duration", type=float, help="Total stream time limit in seconds")
    args = parser.parse_args(argv)
    if args.command == "catalog":
        _print(capabilities())
        return 0
    try:
        options = _options(args.config)
        if args.command == "channels" and args.source == "contec":
            from ._contec_signal import describe_contec

            _print(describe_contec(options.get("device"), allow_reconfigure=options.get("allow_reconfigure", False),
                                   channels=options.get("channels")))
            return 0
        with open_source(args.source, **options) as source:
            if args.command == "channels":
                _print([_channel(channel) for channel in source.list_channels()])
                return 0
            if args.duration is None:
                block = source.read(timeout=args.timeout)
                if block is not None:
                    _print(_block(block))
                    return int(not len(block.raw) and block.detail is not None)
            else:
                for block in source.stream(timeout=args.duration, read_timeout=args.timeout):
                    _print(_block(block))
                    if not len(block.raw) and block.detail is not None:
                        return 1
    except (OSError, ValueError, TypeError, SignalInputError, RecursionError) as exc:
        parser.exit(1, f"Signal input error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
