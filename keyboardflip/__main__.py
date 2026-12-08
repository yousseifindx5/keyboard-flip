"""python -m keyboardflip           starts the desktop app (like main.py)
python -m keyboardflip convert   ...the command line (see: python -m keyboardflip --help)"""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] != "--minimized":
        from keyboardflip.cli import main as cli_main
        sys.exit(cli_main())
    from keyboardflip.app import main as app_main
    app_main()
