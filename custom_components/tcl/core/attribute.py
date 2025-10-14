import logging
from abc import abstractmethod, ABC

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import Platform

from ..helpers import ATTR_NAME

_LOGGER = logging.getLogger(__name__)


class TclAttribute:

    def __init__(self, key: str, display_name: str, platform: Platform, options: dict = {}, ext: dict = {}):
        self._key = key
        self._display_name = display_name
        self._platform = platform
        self._options = options
        self._ext = ext

    @property
    def key(self) -> str:
        return self._key

    @property
    def display_name(self) -> str:
        return self._display_name

    @property
    def platform(self) -> Platform:
        return self._platform

    @property
    def options(self) -> dict:
        return self._options

    @property
    def ext(self) -> dict:
        return self._ext


class TclAttributeParser(ABC):

    @abstractmethod
    def parse_attribute(self, attribute: dict) -> TclAttribute:
        pass

class V1SpecAttributeParser(TclAttributeParser, ABC):

    def parse_attribute(self, attribute: dict) -> TclAttribute:
        # 按钮处理
        if 'bool' in attribute['type']:
            return self._parse_as_switch(attribute)
        # 模式选择
        if 'enum' in attribute['type']:
            return self._parse_as_select(attribute)
        # 数值类型
        if 'int' in attribute['type'] or 'double' in attribute['type'] or 'float' in attribute['type']:
            return self._parse_as_number(attribute)
        # 结构体
        if 'struct' in attribute['type']:
            return self._parse_as_sensor(attribute)

        return None

    @staticmethod
    def _parse_as_sensor(attribute):
        options = {}
        ext = {}
        value_comparison_table = {}
        
        # 保存结构体的整体信息
        ext['struct_info'] = {
            'title': attribute['title'],
            'description': attribute.get('description', ''),
            'function': attribute.get('function', '')
        }
        
        for item in attribute['specs']:
            data_type = item['dataType']['type']
            data_id = item['identifier']
            data_opthons = {}
            data_ext = {
                'name': item['name']  # 保存字段的中文名称
            }
            data_value_comparison_table = {}
            
            # 处理枚举类型
            if 'enum' in data_type:
                for key, value in item['dataType']['specs'].items():
                    data_value_comparison_table[str(key)] = value
                data_opthons['device_class'] = SensorDeviceClass.ENUM
                data_opthons['options'] = list(data_value_comparison_table.values())
                data_ext['value_comparison_table'] = data_value_comparison_table
            
            # 处理数值类型
            if 'int' in data_type or 'double' in data_type or 'float' in data_type:
                specs = item['dataType']['specs']
                data_opthons['device_class'] = "number"
                data_opthons = {
                    'native_min_value': float(specs.get('min', 0)),
                    'native_max_value': float(specs.get('max', 100)),
                    'native_step': float(specs.get('step', 1))
                }
                
                # 添加单位信息
                if 'unit' in specs:
                    data_opthons['native_unit_of_measurement'] = specs['unit']
                    data_ext['unit'] = specs['unit']
                    if 'unitName' in specs:
                        data_ext['unit_name'] = specs['unitName']
            
            # 保存映射类型信息
            if 'mappingType' in item['dataType']:
                data_ext['mapping_type'] = item['dataType']['mappingType']
            
            options[str(data_id)] = data_opthons
            ext[str(data_id)] = data_ext
            value_comparison_table[str(data_id)] = data_value_comparison_table

        return TclAttribute(attribute['identifier'], ATTR_NAME.get(attribute['identifier'],attribute['title']), Platform.SENSOR, options, ext)

    @staticmethod
    def _parse_as_number(attribute):
        step = attribute['specs']
        options = {
            'native_min_value': float(step['min']),
            'native_max_value': float(step['max']),
            'native_unit_of_measurement': step['unit'],
            'native_step': step['step']
        }

        return TclAttribute(attribute['identifier'], ATTR_NAME.get(attribute['identifier'],attribute['title']), Platform.NUMBER, options)

    @staticmethod
    def _parse_as_select(attribute):
        value_comparison_table = {}
        optionslist = []
        for key, value in attribute['specs'].items():
            value_comparison_table[str(key)] = value
            optionslist.append(value)

        ext = {
            'value_comparison_table': attribute['specs']
        }

        options = {
            'options': optionslist
        }

        return TclAttribute(attribute['identifier'], ATTR_NAME.get(attribute['identifier'],attribute['title']), Platform.SELECT, options, ext)

    @staticmethod
    def _parse_as_switch(attribute):
        options = {
            'device_class': SwitchDeviceClass.SWITCH
        }

        return TclAttribute(attribute['identifier'], ATTR_NAME.get(attribute['identifier'],attribute['title']), Platform.SWITCH, options)


class AppChannelAttributeParser(TclAttributeParser, ABC):
    """
    解析APP通道获取的属性数据
    数据格式：properties数组，每个元素包含identifier, dataType, name等字段
    """

    def parse_attribute(self, attribute: dict) -> TclAttribute:
        # 提取dataType信息
        data_type_info = attribute.get('dataType', {})
        data_type = data_type_info.get('type', '')
        specs = data_type_info.get('specs', {})
        access_mode = attribute.get('accessMode', 'rw')  # 默认为读写
        
        # 构建统一格式供解析
        normalized_attribute = {
            'identifier': attribute['identifier'],
            'title': attribute.get('name', attribute['identifier']),
            'type': data_type,
            'specs': specs,
            'description': attribute.get('name', ''),
            'dataType': data_type_info,  # 保留原始dataType信息
            'accessMode': access_mode
        }
        
        # 只读属性统一作为传感器处理
        if access_mode == 'r':
            return self._parse_as_sensor_readonly(normalized_attribute)
        
        # 按钮处理（bool类型）
        if 'bool' in data_type:
            return self._parse_as_switch(normalized_attribute)
        # 模式选择（enum类型）
        if 'enum' in data_type:
            return self._parse_as_select(normalized_attribute)
        # 数值类型
        if 'int' in data_type or 'double' in data_type or 'float' in data_type:
            return self._parse_as_number(normalized_attribute)
        # 数组类型
        if 'array' in data_type:
            return self._parse_as_sensor(normalized_attribute)
        
        return None

    @staticmethod
    def _parse_as_sensor_readonly(attribute):
        """处理只读属性（传感器）"""
        options = {}
        ext = {}
        data_type = attribute['type']
        specs = attribute['specs']
        
        # 处理枚举类型的只读传感器
        if 'enum' in data_type:
            ext['value_comparison_table'] = specs
            ext['mapping_type'] = 'enum'
            ext['mapping'] = specs
            options['device_class'] = SensorDeviceClass.ENUM
            options['options'] = list(specs.values())
        # 处理布尔类型的只读传感器
        elif 'bool' in data_type:
            ext['value_comparison_table'] = specs
            ext['mapping_type'] = 'enum'
            ext['mapping'] = specs
        # 处理数值类型的只读传感器
        elif 'int' in data_type or 'double' in data_type or 'float' in data_type:
            # 设置state_class以支持历史记录和曲线图
            options['state_class'] = SensorStateClass.MEASUREMENT
            unit = specs.get('unit', '')
            if unit and unit != 'NA':
                options['native_unit_of_measurement'] = unit
        
        return TclAttribute(
            attribute['identifier'], 
            ATTR_NAME.get(attribute['identifier'], attribute['title']), 
            Platform.SENSOR, 
            options, 
            ext
        )

    @staticmethod
    def _parse_as_sensor(attribute):
        """处理传感器类型（array和其他只读类型）"""
        options = {}
        ext = {}
        
        data_type_info = attribute.get('dataType', {})
        specs = data_type_info.get('specs', {})
        
        # 处理数组类型
        if 'array' in attribute['type']:
            item_info = specs.get('item', {})
            item_specs = item_info.get('specs', {})
            
            # 如果是enum数组，保存枚举值映射
            if item_info.get('type') == 'enum':
                ext['value_comparison_table'] = item_specs
                options['device_class'] = SensorDeviceClass.ENUM
                options['options'] = list(item_specs.values())
        
        return TclAttribute(
            attribute['identifier'], 
            ATTR_NAME.get(attribute['identifier'], attribute['title']), 
            Platform.SENSOR, 
            options, 
            ext
        )

    @staticmethod
    def _parse_as_number(attribute):
        """处理数值类型"""
        specs = attribute['specs']
        options = {
            'native_min_value': float(specs.get('min', 0)),
            'native_max_value': float(specs.get('max', 100)),
            'native_step': float(specs.get('step', 1))
        }
        
        # 处理单位
        unit = specs.get('unit', '')
        if unit and unit != 'NA':
            options['native_unit_of_measurement'] = unit
        
        return TclAttribute(
            attribute['identifier'], 
            ATTR_NAME.get(attribute['identifier'], attribute['title']), 
            Platform.NUMBER, 
            options
        )

    @staticmethod
    def _parse_as_select(attribute):
        """处理枚举选择类型"""
        value_comparison_table = {}
        options_list = []
        
        specs = attribute['specs']
        for key, value in specs.items():
            value_comparison_table[str(key)] = value
            options_list.append(value)

        ext = {
            'value_comparison_table': specs
        }

        options = {
            'options': options_list
        }

        return TclAttribute(
            attribute['identifier'], 
            ATTR_NAME.get(attribute['identifier'], attribute['title']), 
            Platform.SELECT, 
            options, 
            ext
        )

    @staticmethod
    def _parse_as_switch(attribute):
        """处理开关类型"""
        options = {
            'device_class': SwitchDeviceClass.SWITCH
        }

        return TclAttribute(
            attribute['identifier'], 
            ATTR_NAME.get(attribute['identifier'], attribute['title']), 
            Platform.SWITCH, 
            options
        )
