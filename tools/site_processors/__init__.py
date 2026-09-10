"""
站点处理器模块
包含各个站点的处理逻辑
"""

from .base_processor import BaseSiteProcessor
from .site1_processor import Site1Processor
from .site2_processor import Site2Processor
from .site3_processor import Site3Processor
from .site4_processor import Site4Processor
from .site5_processor import Site5Processor
from .site6_processor import Site6Processor
from .site7_processor import Site7Processor

__all__ = [
    'BaseSiteProcessor',
    'Site1Processor',
    'Site2Processor',
    'Site3Processor',
    'Site4Processor',
    'Site5Processor',
    'Site6Processor',
    'Site7Processor',
]


def get_site_processor(site_index, model, config, modbus_config=None):
    """
    根据站点索引获取对应的处理器
    :param site_index: 站点索引
    :param model: YOLO模型
    :param config: 站点配置
    :param modbus_config: ModBus配置（可选，所有站点统一传入）
    :return: 站点处理器实例
    """
    processors = {
        1: Site1Processor,
        2: Site2Processor,
        3: Site3Processor,
        4: Site4Processor,
        5: Site5Processor,
        6: Site6Processor,
        7: Site7Processor,
    }
    processor_class = processors.get(site_index)
    if processor_class:
        return processor_class(model, config, modbus_config)
    raise ValueError(f"未知的站点索引: {site_index}")
