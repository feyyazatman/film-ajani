"""PyInstaller giriş noktası: Film Ajanı masaüstü uygulaması."""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--self-test":
        from film_ajani.app.selftest import run_selftest

        sys.exit(run_selftest(sys.argv[2]))

    from film_ajani.app.gui import run

    run()
