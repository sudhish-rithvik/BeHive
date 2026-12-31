# BeHive

BeHive is a honeybee hive monitoring prototype. A sensor node reports hive conditions over LoRa to a Raspberry Pi gateway. The gateway sends telemetry to a FastAPI service, and the Android app displays hive readings, alerts, and forecasts.

## Getting started

- Follow the [developer setup guide](docs/setup.md) to configure the backend and connect an Android device.
- Open [the standalone dashboard](index.html) in a browser to explore the web demo.
- See the [backend guide](Backend/README.md) for environment settings and the simulator.

## Components

| Component | Source |
| --- | --- |
| API, persistence, and forecasting | [`Backend/`](Backend/) |
| Raspberry Pi LoRa gateway | [`gateway/`](gateway/) |
| Android app | [`mobile/android/`](mobile/android/) |
| Web dashboard | [`mobile/web/`](mobile/web/) |
| Shared contracts and schemas | [`shared/`](shared/) |

See the [architecture guide](docs/architecture.md) and [packet flow](docs/data-flow.md) for how sensor data reaches the backend and clients.
