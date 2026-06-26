import os
import datetime

import numpy as np
import xarray as xr

import rasterio
from rasterio.warp import calculate_default_transform, reproject, Resampling
from rasterio.crs import CRS

from . import filesystem


datetime_to_millis = lambda date_time: int(date_time.timestamp() * 1000)
millis_to_datetime = lambda millis: datetime.datetime.fromtimestamp(millis / 1000.0)


def write_file_from_response(response, filename):
    with open(filename, 'wb') as f:
        f.write(response.content)


def ensure_raster_crs(raster_filename, epsg_string):
    """
    Ensures that the raster has the specified CRS, if so converts it.
    """
    dest_crs = CRS.from_string(epsg_string)
    with rasterio.open(raster_filename) as src:
        source_crs = src.crs
        if source_crs == dest_crs:
            return raster_filename
        else:
            transform, width, height = calculate_default_transform(source_crs, dest_crs, src.width, src.height, *src.bounds)
            profile = src.profile
            profile.update(
                crs=dest_crs,
                transform=transform,
                width=width,
                height=height
            )
            reprj_raster_filename = filesystem.normpath(os.path.join(filesystem.justpath(raster_filename), f'{filesystem.juststem(raster_filename)}__reprj_{epsg_string.replace(":", "")}.{filesystem.justext(raster_filename)}'))
            with rasterio.open(reprj_raster_filename, "w", **profile) as dst:
                for i in range(1, src.count + 1):
                    reproject(
                        source=rasterio.band(src, i),
                        destination=rasterio.band(dst, i),
                        src_transform=src.transform,
                        src_crs=src.crs,
                        dst_transform=transform,
                        dst_crs=dest_crs,
                        resampling=Resampling.nearest
                    )
            return reprj_raster_filename


def get_data_filename(dataset_name, variable_name, lat_range=None, lon_range=None, time_range=None, extension=''):
    parts_sep = '__'

    dataset_part = f"{dataset_name}__{variable_name}{parts_sep}"
    if lat_range is not None and lon_range is not None:
        lat_min, lat_max = lat_range
        lon_min, lon_max = lon_range
        bbox_part = f"{lon_min:.5f}_{lat_min:.5f}_{lon_max:.5f}_{lat_max:.5f}{parts_sep}"
    else:
        bbox_part = ''
    if time_range is not None:
        time_min = time_range[0] if type(time_range) in [list, tuple] else time_range
        time_max = time_range[1] if type(time_range) in [list, tuple] else None
        time_start_part = datetime.datetime.fromisoformat(str(time_min).replace('.000000000', '')).isoformat() if time_min is not None else None
        time_end_part = datetime.datetime.fromisoformat(str(time_max).replace('.000000000', '')).isoformat() if time_max is not None else None
        if time_start_part is not None and time_end_part is not None:
            time_part = f"{time_start_part}_{time_end_part}"
        elif time_start_part is not None:
            time_part = f"{time_start_part}"
        elif time_end_part is not None:
            time_part = f"{time_end_part}"
        else:
            time_part = ''
    else:
        time_part = ''
    return f"{dataset_part}{bbox_part}{time_part}.{extension}"


def get_raster_filename(dataset_name, variable_name, lat_range, lon_range, time_value):
    return get_data_filename(dataset_name, variable_name, lat_range, lon_range, time_value, 'cog.tif')


def dataset_query(dataset, lat_range, lon_range, time_range):
    query_dataset = dataset.copy()
    if isinstance(lat_range, list) and len(lat_range) == 2:
        query_dataset = query_dataset.sel(lat=slice(lat_range[0], lat_range[1]))
    elif isinstance(lat_range, (float, int)):
        query_dataset = query_dataset.sel(lat=lat_range, method="nearest")

    if isinstance(lon_range, list) and len(lon_range) == 2:
        query_dataset = query_dataset.sel(lon=slice(lon_range[0], lon_range[1]))
    elif isinstance(lon_range, (float, int)):
        query_dataset = query_dataset.sel(lon=lon_range, method="nearest")

    if isinstance(time_range, list) and len(time_range) == 2:
        query_dataset = query_dataset.sel(time=slice(time_range[0], time_range[1]))
    elif isinstance(time_range, str) or isinstance(time_range, datetime.datetime):
        query_dataset = query_dataset.sel(time=time_range, method="nearest")

    return query_dataset


def datasets_to_out_format(dataset, out_format, to_iso_format_columns=[]):
    import json as _json

    def datetime_to_isoformat(ds, datetime_col):
        ds[datetime_col] = ds[datetime_col].dt.strftime('%Y-%m-%dT%H:%M:%S')
        return ds

    if out_format == 'netcdf':
        return str(dataset.to_netcdf())
    elif out_format == 'json':
        for iso_col in to_iso_format_columns:
            dataset = datetime_to_isoformat(dataset, iso_col)
        return _json.loads(dataset.to_dataframe().reset_index().to_json(orient='records'))
    elif out_format == 'dataframe':
        for iso_col in to_iso_format_columns:
            dataset = datetime_to_isoformat(dataset, iso_col)
        return dataset.to_dataframe().reset_index().to_csv(sep=';', index=False, header=True)
    else:
        raise ValueError('Invalid out_format')
