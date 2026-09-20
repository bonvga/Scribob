try:
    # Baked into the frozen build by build.ps1, so the version travels
    # inside the compiled app instead of as a loose, editable text file.
    from version_generated import VERSION
except ImportError:
    from paths import version_path

    def _read_version() -> str:
        try:
            return version_path().read_text(encoding="utf-8").strip()
        except OSError:
            return "?"

    VERSION = _read_version()


def get_version() -> str:
    return VERSION
