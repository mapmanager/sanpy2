"""Isolated draft validation entry point. Exchange JSON only, never recording data."""

import json
import sys


if __name__ == "__main__":
    from dandischema.models import Dandiset
    from pydantic import ValidationError

    try:
        Dandiset.model_validate(json.load(sys.stdin))
    except ValidationError as exc:
        print(json.dumps([(".".join(map(str, issue["loc"])), issue["msg"])
                          for issue in exc.errors(include_input=False)]))
    else:
        print("[]")
