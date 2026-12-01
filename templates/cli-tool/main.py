"""{{proje_adi}} - komut satir araci iskeleti.

Calistirmak icin:  python main.py --help
"""
import argparse
import sys


def topla(sayilar):
    """Sayilari toplar."""
    return sum(sayilar)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="{{proje_adi}}",
        description="Basit komut satir araci.")
    parser.add_argument("sayilar", nargs="*", type=float,
                        help="Toplanacak sayilar")
    parser.add_argument("--ters", action="store_true",
                        help="Toplama yerine carpma")
    args = parser.parse_args(argv)

    if not args.sayilar:
        parser.print_help()
        return 0
    sonuc = 1
    for s in args.sayilar:
        sonuc = sonuc * s if args.ters else sonuc + s
    print("Sonuc:", sonuc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
