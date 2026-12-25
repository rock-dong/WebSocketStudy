"""Lab 07 check: the gateway serves the console. (Try the page itself by hand.)"""
import urllib.request

from tools.harness import Stack, check

FILES = ["/slides/", "/console/", "/console/app.js", "/dogclient.js", "/style.css", "/vendor/index.css",
         "/vendor/vue.global.prod.js", "/vendor/index.full.min.js"]


def main():
    with Stack() as stack:
        stack.board()
        base = f"http://127.0.0.1:{stack.gateway()}"
        for path in FILES:
            with urllib.request.urlopen(base + path, timeout=3) as response:
                check(response.status == 200 and response.read(), f"served {path}")
        with urllib.request.urlopen(base + "/", timeout=3) as response:
            check(response.url.endswith("/console/"), "/ opens the console")


if __name__ == "__main__":
    main()
