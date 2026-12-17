"""
Build the Lambda deployment zip.

Lambda needs model.py and lambda_function.py side by side at the root of the
archive, because lambda_function.py does `from model import ...`.

    python backend/build.py

produces backend/band-kamra-lambda.zip, ready to upload in the Lambda console.
"""

import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FILES = [
    (os.path.join(ROOT, "model", "model.py"), "model.py"),
    (os.path.join(HERE, "lambda_function.py"), "lambda_function.py"),
]

OUT = os.path.join(HERE, "band-kamra-lambda.zip")


def main() -> None:
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as bundle:
        for source, name in FILES:
            if not os.path.exists(source):
                raise SystemExit(f"missing: {source}")
            bundle.write(source, name)
            print(f"  added {name}")

    size_kb = os.path.getsize(OUT) / 1024
    print(f"\nbuilt {OUT}  ({size_kb:.1f} KB)")
    print("upload this in the Lambda console, handler: lambda_function.lambda_handler")


if __name__ == "__main__":
    main()
