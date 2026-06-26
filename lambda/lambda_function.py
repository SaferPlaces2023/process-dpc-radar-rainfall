from process_dpc_radar_retriever import parse_event
from process_dpc_radar_retriever import run_dpc_radar_retriever as main_function


def lambda_handler(event, context):
    """
    lambda_handler - lambda function
    """
    kwargs = parse_event(event, main_function)

    res = main_function(**kwargs)

    return {
        "statusCode": 200,
        "body": {
            "result": res
        }
    }


if __name__ == "__main__":
    event = {
        "lat_range": [43.8, 44.2],
        "long_range": [12.4, 12.9],
        "time_range": ["2025-03-18T10:00:00", "2025-03-18T11:00:00"],
        "out_format": "json",
        "debug": "false"
    }

    kwargs = parse_event(event, main_function)
    res = main_function(**kwargs)
    print(res)
