"""Command line: convert text between keyboard layouts (works on any OS for the built-in layouts).

    kbflip convert --from en --to ar "hello"          ->  اثممخ
    kbflip convert -f en -t ar --both-ways "اثممخ"    ->  hello
    echo ghbdtn | kbflip convert -f en -t ru          ->  привет
    kbflip layouts                                     lists languages and layouts
    kbflip app                                         starts the desktop app (Windows)
"""
import argparse
import sys

from . import __version__
from .engine import pick_direction
from .layouts import DEFAULT_LAYOUTS, LANGUAGES, LAYOUT_INFO, STATIC, LayoutUnavailable, convert_between


def _layout_for(code, chosen):
    if chosen:
        if chosen not in LANGUAGES[code]["layouts"]:
            raise SystemExit("kbflip: %s is not one of the %s layouts (%s)"
                             % (chosen, code, ", ".join(LANGUAGES[code]["layouts"])))
        return chosen
    return DEFAULT_LAYOUTS[code]


def convert(args):
    text = " ".join(args.text) if args.text else sys.stdin.read()
    layouts = {args.src: _layout_for(args.src, args.from_layout), args.dst: _layout_for(args.dst, args.to_layout)}
    src, dst = args.src, args.dst
    if src == dst:
        raise SystemExit("kbflip: --from and --to are the same language")
    try:
        if args.both_ways:
            src, dst = pick_direction(src, dst, text, layouts.get)
        result = convert_between(text, layouts[src], layouts[dst])
    except LayoutUnavailable as e:
        raise SystemExit("kbflip: the %s layout is read from Windows itself and isn't available here" % e) from None
    if args.text:
        print(result)
    else:
        sys.stdout.write(result)  # from standard input: keep its line breaks as they were
    return 0


def list_layouts(_args):
    for code, info in LANGUAGES.items():
        names = []
        for layout_id in info["layouts"]:
            mark = "" if layout_id in STATIC else " (Windows only)"
            names.append("%s = %s%s" % (layout_id, LAYOUT_INFO[layout_id][0], mark))
        print("%-3s %s" % (code, "; ".join(names)))
    return 0


def start_app(_args):
    from .app import main as app_main
    app_main()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="kbflip", description="Fix text typed with the wrong keyboard layout.",
        epilog="Example: kbflip convert --from en --to ar \"hello\"")
    parser.add_argument("--version", action="version", version="Keyboard Flip " + __version__)
    sub = parser.add_subparsers(dest="command", metavar="command")

    c = sub.add_parser("convert", help="convert text typed on one keyboard layout into another")
    c.add_argument("text", nargs="*", help="the text (read from standard input when left out)")
    c.add_argument("-f", "--from", dest="src", required=True, choices=list(LANGUAGES), metavar="LANG",
                   help="language of the keyboard the text was typed with: " + ", ".join(LANGUAGES))
    c.add_argument("-t", "--to", dest="dst", required=True, choices=list(LANGUAGES), metavar="LANG",
                   help="language it was meant to be in")
    c.add_argument("-b", "--both-ways", action="store_true",
                   help="work out which of the two keyboards the text was typed with")
    c.add_argument("--from-layout", help="a specific layout for --from, e.g. ar-102 (see: kbflip layouts)")
    c.add_argument("--to-layout", help="a specific layout for --to")
    c.set_defaults(func=convert)

    sub.add_parser("layouts", help="list the languages and keyboard layouts").set_defaults(func=list_layouts)
    sub.add_parser("app", help="start the desktop app (Windows)").set_defaults(func=start_app)
    return parser


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")  # pipes and files get UTF-8 whatever the console code page
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
