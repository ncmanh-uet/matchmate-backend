"""Check a Docker image archive for runtime credentials and private files."""

import argparse
import json
import tarfile
from os import getenv
from pathlib import Path, PurePosixPath

from dotenv import dotenv_values

RUNTIME_CREDENTIALS = {
    "JWT_SECRET_KEY",
    "DATABASE_URL",
    "MATCHMATE_DOCKER_DATABASE_URL",
    "MEMBER2_POSTGRES_PASSWORD",
    "POSTGRES_PASSWORD",
}


def contains_credentials(stream, credentials: tuple[bytes, ...]) -> bool:
    overlap_start = 1 - max(map(len, credentials))
    overlap = b""
    while chunk := stream.read(64 * 1024):
        data = overlap + chunk
        if any(value in data for value in credentials):
            return True
        overlap = data[overlap_start:]
    return False


def check_image(
    archive: Path,
    signing_key: bytes,
    database_url: bytes = b"",
    database_password: bytes = b"",
) -> None:
    if len(signing_key) < 32:
        raise ValueError("The credential check requires a runtime JWT key of at least 32 bytes")
    credentials = tuple(value for value in (signing_key, database_url, database_password) if value)

    with tarfile.open(archive, "r:*") as image:
        manifest = json.load(image.extractfile("manifest.json"))
        if not manifest:
            raise ValueError("The image archive has no manifest entries")
        for entry in manifest:
            config_bytes = image.extractfile(entry["Config"]).read()
            config = json.loads(config_bytes)
            image_env = config["config"].get("Env") or []
            env_names = {item.partition("=")[0] for item in image_env}
            if RUNTIME_CREDENTIALS & env_names or any(
                value in config_bytes for value in credentials
            ):
                raise ValueError("The image configuration contains runtime credentials")

            for layer_name in entry["Layers"]:
                with tarfile.open(fileobj=image.extractfile(layer_name), mode="r|*") as layer:
                    for member in layer:
                        path = PurePosixPath(member.name.lstrip("/"))
                        if path.parts[:1] == ("app",) and (
                            "artifacts" in path.parts
                            or path.name == ".env"
                            or path.name.startswith(".env.")
                            or path.name == "privkey.pem"
                            or ".db" in path.suffixes
                            or path.match("*.db-*")
                            or ".sqlite" in path.suffixes
                            or ".sqlite3" in path.suffixes
                            or path.match("*.sqlite*-*")
                        ):
                            raise ValueError("An application image layer contains a private file")
                        if member.isfile() and contains_credentials(
                            layer.extractfile(member), credentials
                        ):
                            raise ValueError("An image layer contains runtime credentials")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="File produced by docker image save")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    settings = dotenv_values(args.env_file)
    signing_key = (getenv("JWT_SECRET_KEY") or settings.get("JWT_SECRET_KEY") or "").encode("utf-8")
    database_url = (getenv("DATABASE_URL") or settings.get("DATABASE_URL") or "").encode("utf-8")
    database_password = (
        getenv("POSTGRES_PASSWORD") or settings.get("POSTGRES_PASSWORD") or ""
    ).encode("utf-8")
    try:
        check_image(args.archive, signing_key, database_url, database_password)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print("Image configuration and layer credential checks passed.")


if __name__ == "__main__":
    main()
