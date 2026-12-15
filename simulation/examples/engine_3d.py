"""Run a local 3D viewer for the JetCat P1000-PRO PathSim simulation."""

from argparse import ArgumentParser

from simulation.visualization.engine_3d.server import EngineServer


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with EngineServer((args.host, args.port)) as server:
        print(f"Mini-FADEC 3D  http://{args.host}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
