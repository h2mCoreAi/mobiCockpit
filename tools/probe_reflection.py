"""Ask the telemetry server to describe itself via gRPC reflection (read-only)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import grpc

from cockpit.wire import encode, flatten

TARGET = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1:50051"
for svc in ("grpc.reflection.v1.ServerReflection", "grpc.reflection.v1alpha.ServerReflection"):
    with grpc.insecure_channel(TARGET) as ch:
        call = ch.stream_stream("/%s/ServerReflectionInfo" % svc,
                                request_serializer=lambda b: b, response_deserializer=lambda b: b)
        try:
            for resp in call(iter([encode({7: "*"})]), timeout=5):
                print(svc, "->", flatten(resp))
                break
        except grpc.RpcError as e:
            print(svc, "->", e.code().name, e.details())
