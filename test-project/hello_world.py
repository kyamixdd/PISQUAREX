"""Small runnable example project."""


def greeting(name: str = "world") -> str:
    """Return a friendly greeting."""
    return f"Hello, {name}!"


def main() -> None:
    print(greeting())


if __name__ == "__main__":
    main()
