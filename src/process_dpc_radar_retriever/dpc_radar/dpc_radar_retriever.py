import os
import time
import datetime

import numpy as np
import xarray as xr
import requests

import rasterio

from gdal2numpy.module_Numpy2GTiff import Numpy2GTiffMultiBanda

from ..cli.module_log import Logger
from ..utils import filesystem, module_s3, module_rasters
from ..utils.status_exception import StatusException
from ..utils.filesystem import tempdir


class _DPCRadarRetriever():
    """
    Class to retrieve radar rainfall data from the DPC (Dipartimento Protezione Civile) API.
    """

    name = 'DPCRadarRetrieverProcessor'

    dataset_name = 'DPC'
    variable_name = 'SRI'

    _data_provider_service = "https://radar-api.protezionecivile.it"

    # if DPC_PROCESSOR_MODE use tempdir else use current working directory
    _tmp_data_folder = tempdir(f'{name}_tmp') if os.getenv('DPC_PROCESSOR_MODE') == "lambda" else os.path.join(os.getcwd(), f'{name}_tmp')

    def __init__(self):
        self._product_download_url = os.path.join(self._data_provider_service, 'downloadProduct')

        if not os.path.exists(self._tmp_data_folder):
            os.makedirs(self._tmp_data_folder)


    # REGION: [ Argument validation ] ----------------------------------------

    def argument_validation(self, **kwargs):
        """
        Validate the arguments passed to the retriever.
        """

        lat_range = kwargs.get('lat_range', None)
        long_range = kwargs.get('long_range', None)
        time_range = kwargs.get('time_range', None)
        time_start = time_range[0] if type(time_range) in [list, tuple] else time_range
        time_end = time_range[1] if type(time_range) in [list, tuple] else None
        strict_time_range = kwargs.get('strict_time_range', False)
        out_format = kwargs.get('out_format', None)
        bucket_destination = kwargs.get('bucket_destination', None)
        out = kwargs.get('out', None)

        if lat_range is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a lat_range')
        if type(lat_range) is not list or len(lat_range) != 2:
            raise StatusException(StatusException.INVALID, 'lat_range must be a list of 2 elements')
        if type(lat_range[0]) not in [int, float] or type(lat_range[1]) not in [int, float]:
            raise StatusException(StatusException.INVALID, 'lat_range elements must be float')
        if lat_range[0] < -90 or lat_range[0] > 90 or lat_range[1] < -90 or lat_range[1] > 90:
            raise StatusException(StatusException.INVALID, 'lat_range elements must be in the range [-90, 90]')
        if lat_range[0] > lat_range[1]:
            raise StatusException(StatusException.INVALID, 'lat_range[0] must be less than lat_range[1]')

        if long_range is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a long_range')
        if type(long_range) is not list or len(long_range) != 2:
            raise StatusException(StatusException.INVALID, 'long_range must be a list of 2 elements')
        if type(long_range[0]) not in [int, float] or type(long_range[1]) not in [int, float]:
            raise StatusException(StatusException.INVALID, 'long_range elements must be float')
        if long_range[0] < -180 or long_range[0] > 180 or long_range[1] < -180 or long_range[1] > 180:
            raise StatusException(StatusException.INVALID, 'long_range elements must be in the range [-180, 180]')
        if long_range[0] > long_range[1]:
            raise StatusException(StatusException.INVALID, 'long_range[0] must be less than long_range[1]')

        if time_start is None:
            raise StatusException(StatusException.INVALID, 'Cannot process without a time valued')
        if type(time_start) is not str:
            raise StatusException(StatusException.INVALID, 'time_start must be a string')
        try:
            time_start = datetime.datetime.fromisoformat(time_start)
        except ValueError:
            raise StatusException(StatusException.INVALID, 'time_start must be a valid datetime iso-format string')

        if time_end is not None:
            if type(time_end) is not str:
                raise StatusException(StatusException.INVALID, 'time_end must be a string')
            try:
                time_end = datetime.datetime.fromisoformat(time_end)
            except ValueError:
                raise StatusException(StatusException.INVALID, 'time_end must be a valid datetime iso-format string')
            if time_start > time_end:
                raise StatusException(StatusException.INVALID, 'time_start must be less than time_end')

        if strict_time_range is not None:
            if type(strict_time_range) is not bool:
                raise StatusException(StatusException.INVALID, 'strict_time_range must be a boolean')

        if out_format is not None:
            if type(out_format) is not str:
                raise StatusException(StatusException.INVALID, 'out_format must be a string or null')
            if out_format not in ['netcdf', 'json', 'dataframe']:
                raise StatusException(StatusException.INVALID, 'out_format must be one of ["netcdf", "json", "dataframe"]')

        if bucket_destination is not None:
            if type(bucket_destination) is not str:
                raise StatusException(StatusException.INVALID, 'bucket_destination must be a string')
            if not bucket_destination.startswith('s3://'):
                raise StatusException(StatusException.INVALID, 'bucket_destination must start with "s3://"')

        if out is not None:
            if type(out) is not str:
                raise StatusException(StatusException.INVALID, 'out must be a string')
            dirname, _ = os.path.split(out)
            if dirname != '' and not os.path.exists(dirname):
                os.makedirs(dirname)

        # DOC: Snap to the 5-minute radar grid
        time_start = time_start.replace(minute=(time_start.minute // 5) * 5, second=0, microsecond=0)
        time_end = time_end.replace(minute=(time_end.minute // 5) * 5, second=0, microsecond=0) if time_end is not None else time_start + datetime.timedelta(hours=1)

        return {
            'lat_range': lat_range,
            'long_range': long_range,
            'time_start': time_start,
            'time_end': time_end,
            'strict_time_range': strict_time_range,
            'out_format': out_format,
            'bucket_destination': bucket_destination,
            'out': out,
        }


    # REGION: [ Data retrieval ] ---------------------------------------------

    def request_product_download(self, product, date_time):
        headers = {
            "Content-Type": "application/json"
        }
        params = {
            'productType': product,
            'productDate': module_rasters.datetime_to_millis(date_time)
        }
        response = requests.post(self._product_download_url, headers=headers, json=params, stream=True)
        status = response.ok
        return status, response


    def retrieve_data(self, time_start, time_end=None, minutes_delta=5):
        datetime_list = []
        if time_end is not None:
            current_time = time_start
            while current_time <= time_end:
                datetime_list.append(current_time)
                current_time += datetime.timedelta(minutes=minutes_delta) if minutes_delta < 60 else datetime.timedelta(hours=1)
            if time_end not in datetime_list:
                datetime_list.append(time_end)
        else:
            datetime_list.append(time_start)

        filename_info_list = []
        for moment in datetime_list:
            retry_times = 3
            success = False
            status_product_download, response_product_download = self.request_product_download(self.variable_name, moment)
            while retry_times > 0 and not success:
                if status_product_download and len(response_product_download.content) > 0:
                    download_filename = os.path.join(self._tmp_data_folder, f'{self.variable_name}_{moment.isoformat()}.tif')
                    product_data = requests.get(response_product_download.json()['url'])
                    module_rasters.write_file_from_response(product_data, download_filename)
                    filename_info_list.append((moment, download_filename))
                    success = True
                elif retry_times - 1 > 0:
                    retry_times -= 1
                    Logger.warning(f'Retrying to download product "{self.variable_name}" for time "{moment.isoformat()}"... ({retry_times} retries left)')
                    time.sleep(5)  # Wait before retrying
                else:
                    retry_times = 0
                    Logger.error(f'[{response_product_download.status_code}] - Error during data retrieving (product "{self.variable_name}" for time "{moment.isoformat()}"). Server response: {response_product_download.content.decode("utf-8")}')
            else:
                if not success:
                    Logger.error(f'[{response_product_download.status_code}] - Error during data retrieving (product "{self.variable_name}" for time "{moment.isoformat()}"). Server response: {response_product_download.content.decode("utf-8")}')

        return filename_info_list


    def create_dataset(self, filename_info_list):
        datasets = []
        longitudes = None
        latitudes = None

        for ifns, (time_stamp, data_filename) in enumerate(filename_info_list):
            data_filename = module_rasters.ensure_raster_crs(data_filename, epsg_string="EPSG:4326")
            prod_raster = rasterio.open(data_filename)
            if ifns == 0:
                bounds = prod_raster.bounds
                res_x, res_y = prod_raster.res
                longitudes = np.arange(bounds.left, bounds.right, res_x)
                latitudes = np.arange(bounds.bottom, bounds.top, res_y)

            band_values = np.flipud(prod_raster.read(1))
            band_values = np.where(band_values == -9999.0, np.nan, band_values)

            ds = xr.Dataset(
                {
                    self.variable_name: (["time", "lat", "lon"], [band_values])
                },
                coords={
                    "time": [time_stamp],
                    "lat": latitudes,
                    "lon": longitudes
                }
            )
            datasets.append(ds)

        ds = xr.concat(datasets, dim='time')
        ds = ds.assign_coords(
            lat=np.round(ds.lat.values, 6),
            lon=np.round(ds.lon.values, 6),
        )
        ds = ds.sortby('time')

        ds[self.variable_name] = ds[self.variable_name] / 12  # INFO: conversion from mm/h to mm / 5min
        ds[f'{self.variable_name}__CUMSUM'] = ds[self.variable_name].cumsum(dim='time', skipna=True)

        return ds


    def create_timestamp_raster(self, dataset):
        timestamps = [datetime.datetime.fromisoformat(str(ts).replace('.000000000', '')) for ts in dataset.time.values]

        merged_raster_filename = module_rasters.get_raster_filename(
            self.dataset_name, self.variable_name,
            None,
            None,
            (None, dataset.time.values[-1])
        )
        merged_raster_filepath = os.path.join(self._tmp_data_folder, merged_raster_filename)

        xmin, xmax = dataset.lon.min().item(), dataset.lon.max().item()
        ymin, ymax = dataset.lat.min().item(), dataset.lat.max().item()
        nx, ny = dataset.dims['lon'], dataset.dims['lat']
        pixel_size_x = (xmax - xmin) / nx
        pixel_size_y = (ymax - ymin) / ny

        data = dataset.sortby('lat', ascending=False)[self.variable_name].values
        geotransform = (xmin, pixel_size_x, 0, ymax, 0, -pixel_size_y)
        projection = dataset.attrs.get('crs', 'EPSG:4326')

        Numpy2GTiffMultiBanda(
            data,
            geotransform,
            projection,
            merged_raster_filepath,
            format="COG",
            save_nodata_as=-9999.0,
            metadata={
                'band_names': [ts.isoformat() for ts in timestamps],
                'type': 'rainfall',
                'um': 'mm'
            }
        )

        return merged_raster_filepath


    # REGION: [ Run ] --------------------------------------------------------

    def run(
        self,
        lat_range=None,
        long_range=None,
        time_range=None,
        strict_time_range=False,
        out_format=None,
        bucket_destination=None,
        out=None,
        **kwargs
    ):
        """
        Run the DPC Radar Rainfall Retriever.
        """

        try:

            # DOC: Validate the arguments
            validated_args = self.argument_validation(
                lat_range=lat_range,
                long_range=long_range,
                time_range=time_range,
                strict_time_range=strict_time_range,
                out_format=out_format,
                bucket_destination=bucket_destination,
                out=out,
            )
            lat_range = validated_args['lat_range']
            long_range = validated_args['long_range']
            time_start = validated_args['time_start']
            time_end = validated_args['time_end']
            out_format = validated_args['out_format']
            bucket_destination = validated_args['bucket_destination']
            out = validated_args['out']
            Logger.debug(f"Running DPC Radar Retriever with parameters: {validated_args}")

            # DOC: Retrieve data from DPC API
            filename_info_list = self.retrieve_data(time_start, time_end, minutes_delta=5)
            if len(filename_info_list) == 0:
                raise StatusException(StatusException.SKIPPED, 'No data available for the requested time range')
            Logger.debug(f"Retrieved {len(filename_info_list)} radar products")

            # DOC: Aggregate all datasets
            timeserie_dataset = self.create_dataset(filename_info_list)

            # DOC: Query based on spatio-temporal range
            query_dataset = module_rasters.dataset_query(timeserie_dataset, lat_range, long_range, [time_start, time_end])

            # DOC: Generate merged timestamp multiband raster
            merged_raster_filepath = self.create_timestamp_raster(query_dataset)

            # DOC: Upload to S3 if a bucket destination is provided
            merged_raster_s3_uri = None
            if bucket_destination is not None:
                merged_raster_s3_uri = f'{bucket_destination}/{os.path.basename(merged_raster_filepath)}'
                upload_status = module_s3.s3_upload(merged_raster_filepath, merged_raster_s3_uri)
                if not upload_status:
                    raise StatusException(StatusException.ERROR, f"Failed to upload data to bucket {merged_raster_s3_uri}")
                Logger.debug(f"Data stored in bucket: {merged_raster_s3_uri}")

            # DOC: Prepare output dataset
            out_data = dict()
            if out_format is not None:
                out_dataset = module_rasters.datasets_to_out_format(query_dataset, out_format, to_iso_format_columns=['time'])
                out_data = {'data': out_dataset}
                if out is not None:
                    if out_format == 'netcdf':
                        query_dataset.to_netcdf(out)
                    else:
                        import json as _json
                        with open(out, 'w') as f:
                            if out_format == 'json':
                                _json.dump(out_dataset, f)
                            else:
                                f.write(out_dataset)
                    Logger.debug(f"Output written to {out}")

            outputs = {
                'status': 'OK',
                **({'s3_uri': merged_raster_s3_uri} if merged_raster_s3_uri is not None else {}),
                **({'filepath': out} if out is not None else {}),
                **out_data
            }
            Logger.debug("Outputs prepared")

            # DOC: Clean up temporary data folder
            filesystem.garbage_folders(self._tmp_data_folder)
            Logger.debug(f'Cleaned up temporary data folder: {self._tmp_data_folder}')

            return outputs

        except Exception as ex:
            filesystem.garbage_folders(self._tmp_data_folder)
            Logger.debug(f'Cleaned up temporary data folder: {self._tmp_data_folder} before raising exception')
            raise ex
