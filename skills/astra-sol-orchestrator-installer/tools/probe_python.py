"""Read-only interpreter probe for the PowerShell launcher.

Use a script file, not Python -c with embedded quote characters: Windows
PowerShell 5.1 / Legacy native argument passing can remove those quotes.
Syntax intentionally remains simple enough to report an older Python 3.
Run with -I -B to avoid user site startup and bytecode-cache creation.
"""
import json
import sys

MARKER = 'ASTRA_PYTHON_PROBE:'


def probe():
    result = {
        'ok': False,
        'version': list(sys.version_info[:3]),
        'executable': sys.executable,
        'platform': sys.platform,
        'reason': '',
    }
    if sys.version_info < (3, 11):
        result['reason'] = 'Python 3.11+ is required; this interpreter is too old.'
        return result
    try:
        import tomllib
        tomllib.loads('probe = true')
    except Exception as exc:
        result['reason'] = 'tomllib is unavailable or broken: ' + str(exc)
        return result
    result['ok'] = True
    result['reason'] = 'Python version and required standard library are available.'
    return result


def main():
    result = probe()
    print(MARKER + json.dumps(result, ensure_ascii=True))
    return 0 if result['ok'] else 11


if __name__ == '__main__':
    sys.exit(main())
