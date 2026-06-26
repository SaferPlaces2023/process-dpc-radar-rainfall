# process-dpc-radar-retriever

PyGeoAPI process to retrieve radar rainfall data from the **DPC (Dipartimento Protezione Civile)** API.

## Overview

This package provides a retriever for DPC radar rainfall (`SRI` product) data. It can run in two modes:

- **local**: the retriever logic runs in-process (default, backward compatible)
- **lambda**: the PyGeoAPI processor invokes an AWS Lambda function that performs the retrieval

The retriever fetches 5-minute radar products from the DPC API for a given spatial and temporal range, converts them into a cumulative rainfall raster, and optionally uploads the result to an S3 bucket.

## Installation

```bash
pip install .
```

To include the PyGeoAPI processor:

```bash
pip install ".[pygeoapi]"
```

## Usage

### CLI

```bash
dpc-radar-retriever \
  --lat_range 43.8 44.2 \
  --long_range 12.4 12.9 \
  --time_range 2025-03-18T10:00:00 2025-03-18T11:00:00 \
  --out_format json
```

### Python

```python
from process_dpc_radar_retriever import run_dpc_radar_retriever

result = run_dpc_radar_retriever(
    lat_range=[43.8, 44.2],
    long_range=[12.4, 12.9],
    time_range=["2025-03-18T10:00:00", "2025-03-18T11:00:00"],
    out_format="json",
)
```

## Configuration

Copy `.env.example` to `.env` and set the values:

| Variable | Description |
| --- | --- |
| `DPC_PROCESSOR_MODE` | `local` or `lambda` |
| `DPC_RETRIEVER_LAMBDA_FUNCTION_NAME` | Lambda function name (required when mode is `lambda`) |
| `AWS_REGION` | AWS region (default `us-east-1`) |
| `INT_API_TOKEN` | Token required by the PyGeoAPI process |

## Parameters

| Parameter | Description |
| --- | --- |
| `lat_range` | Latitude range `[lat_min, lat_max]` in EPSG:4326 |
| `long_range` | Longitude range `[long_min, long_max]` in EPSG:4326 |
| `time_range` | Time range `[time_start, time_end]` in ISO-8601 (UTC) |
| `strict_time_range` | Check data availability until requested end time |
| `out` | Output file path |
| `out_format` | Output format: `netcdf`, `json`, or `dataframe` |
| `bucket_destination` | Optional S3 destination for the output |

## Deployment

A GitHub Actions workflow (`.github/workflows/docker-build.yml`) builds the Docker image and pushes it to the AWS ECR registry, then creates or updates the `dpc-radar-retriever` Lambda function.

## License

MIT
