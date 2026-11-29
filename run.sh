#!/bin/sh
exec python3 "$(dirname "$0")/minibook_parser.py" "$@"
