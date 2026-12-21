import argparse

from .access import provision
from .session import Store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--web-policies", action="store_true", help="Provision PostgreSQL member access after migration"
    )
    args = parser.parse_args()
    store = Store()
    store.setup()
    if args.web_policies:
        provision(store)
    print("Ryvex Watch schema ready.")


if __name__ == "__main__":
    main()
