"""Serve a standalone physical OPEN session over a local Unix socket."""

import argparse
from dataclasses import asdict
from pathlib import Path
import socket

from .isaac_robot import OpenJob
from .isaac_transport import Connection, ProtocolError


DEFAULT_SOCKET = Path(__file__).resolve().parents[1] / "outputs" / "isaac-open.sock"


class WorkerClient:
    """The caller owns policy inference. The worker owns physics and cameras."""

    def __init__(self, socket_path, timeout=600.0):
        peer = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            peer.settimeout(timeout)
            peer.connect(str(socket_path))
            self.connection = Connection(peer, timeout_sec=timeout)
        except BaseException:
            peer.close()
            raise
        self.request_id = 0

    def request(self, operation, *, arguments=None, arrays=None):
        self.request_id += 1
        try:
            self.connection.send({"id": self.request_id, "operation": operation, "arguments": arguments}, arrays)
            response = self.connection.receive()
            if response.metadata.get("id") != self.request_id:
                raise ProtocolError("response does not match request")
            if "error" in response.metadata:
                raise RuntimeError(response.metadata["error"])
        except BaseException:
            self.connection.close()
            raise
        return response.metadata, response.arrays

    def reset(self, job):
        return self.request("reset", arguments=asdict(job))

    def observe(self):
        return self.request("observe")

    def step(self, actions):
        return self.request("step", arrays=actions)

    def __enter__(self):
        return self

    def __exit__(self, error_type, *_):
        try:
            if error_type is None and not self.connection.closed:
                self.request("close")
        finally:
            self.connection.close()


def serve(connection, physics):
    expected_id, ready = 1, False
    while True:
        request = connection.receive(wait_for_message=True)
        message_id = request.metadata.get("id")
        if type(message_id) is not int or message_id != expected_id:
            raise ProtocolError("out-of-order request")
        expected_id += 1
        operation = request.metadata.get("operation")
        try:
            if operation == "reset":
                meta, arrays = physics.reset(OpenJob.from_dict(request.metadata["arguments"]))
                ready = True
            elif operation == "close":
                physics.close()
                connection.send({"id": message_id, "closed": True})
                return
            elif not ready:
                raise ValueError("reset a job before observing or stepping")
            elif operation == "step":
                meta, arrays = physics.step(request.arrays)
            elif operation == "observe":
                meta, arrays = physics.observe()
            else:
                raise ValueError(f"unsupported operation: {operation}")
        except Exception as error:
            connection.send({"id": message_id, "error": f"{type(error).__name__}: {error}"})
            raise
        connection.send({"id": message_id, **meta}, arrays)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET, help="default: outputs/isaac-open.sock")
    parser.add_argument("--gpu", type=int, default=0, help="Isaac-visible GPU ordinal")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args()
    args.socket.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the socket before starting Kit. bind() refuses to replace an
    # existing worker, and a failed bind must not unlink its socket.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(args.socket))
        try:
            args.socket.chmod(0o660)
            from isaacsim import SimulationApp

            app = SimulationApp({"headless": not args.gui, "active_gpu": args.gpu,
                                 "physics_gpu": args.gpu, "multi_gpu": False})
            try:
                from .isaac_physics import IsaacOpen

                physics = IsaacOpen(app)
                try:
                    listener.listen(1)
                    print(f"Isaac OPEN worker ready: {args.socket}", flush=True)
                    peer, _ = listener.accept()
                    with Connection(peer, timeout_sec=args.timeout) as connection:
                        serve(connection, physics)
                finally:
                    physics.close()
            finally:
                app.close(skip_cleanup=True)
        finally:
            args.socket.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
