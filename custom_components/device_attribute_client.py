#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TCL智能家电设备属性查询客户端
实现对 /v1/dsltemplate/multi_identifier API的请求
用于获取设备产品模板中的属性定义
"""

import json
import requests
import logging
import time
import jwt
import sys
from typing import Dict, Optional, List, Any
from dataclasses import dataclass

# 修复Windows下的UTF-8输出问题
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class ProductMiotInfo:
    """产品MIOT信息，对应Java中的ProductIdentifierBean"""
    product_key: str
    identifiers: List[str] = None
    type: str = None
    version: str = None

    def to_dict(self) -> Dict:
        result = {
            'productKey': self.product_key
        }
        # 如果identifiers为None，则不包含该字段（查询所有属性）
        if self.identifiers is not None:
            result['identifiers'] = self.identifiers
        if self.type:
            result['type'] = self.type
        if self.version:
            result['version'] = self.version
        return result


class TCLDeviceAttributeClient:
    """TCL设备属性查询客户端"""

    def __init__(self, auth_file: str = "tcl_auth.json"):
        """
        初始化设备属性查询客户端

        Args:
            auth_file: 认证文件路径
        """
        self.auth_file = auth_file
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'TCL+/Android',
            'Accept': 'application/json'
        })

        # 认证信息
        self.auth_info = None
        self.load_auth()

    def load_auth(self) -> bool:
        """从文件加载认证信息"""
        try:
            with open(self.auth_file, 'r', encoding='utf-8') as f:
                auth_data = json.load(f)

            # 恢复认证信息
            auth_info_data = auth_data.get('auth_info', {})
            self.auth_info = {
                'access_token': auth_info_data.get('access_token', ''),
                'refresh_token': auth_info_data.get('refresh_token', ''),
                'user_id': auth_info_data.get('user_id'),
                'mqtt_server': auth_info_data.get('mqtt_server')
            }

            logger.info("✅ 认证信息加载成功")
            return True

        except FileNotFoundError:
            logger.error(f"认证文件不存在: {self.auth_file}")
            return False
        except Exception as e:
            logger.error(f"加载认证信息失败: {e}")
            return False

    def ensure_token_valid(self) -> bool:
        """确保Token有效"""
        if not self.auth_info or not self.auth_info.get('access_token'):
            logger.error("未找到有效的认证信息")
            return False

        # 检查AccessToken是否过期
        try:
            payload = jwt.decode(self.auth_info['access_token'], options={"verify_signature": False})
            exp_time = payload.get('exp', 0)

            if exp_time < time.time():
                logger.warning("AccessToken已过期")
                return False

        except Exception as e:
            logger.error(f"Token验证失败: {e}")
            return False

        return True

    def get_device_list(self) -> Dict[str, Any]:
        """查询用户设备列表"""
        if not self.ensure_token_valid():
            return {
                'success': False,
                'error': '认证信息无效',
                'data': None
            }

        try:
            logger.info("开始查询设备列表...")
            
            api_url = "https://io.zx.tcljd.com/v1/tclplus/user/user_devices"
            
            headers = {
                'accessToken': self.auth_info['access_token'],
                'platform': 'android',
                'appVersion': '5.0.2',
                'iotSdkVersion': '5.0.2'
            }
            
            response = self.session.get(
                api_url,
                headers=headers,
                timeout=15
            )
            
            logger.info(f"响应状态码: {response.status_code}")
            
            if response.status_code != 200:
                return {
                    'success': False,
                    'error': f'HTTP状态码错误: {response.status_code}',
                    'data': None
                }
            
            result = response.json()
            logger.info(f"响应内容: {json.dumps(result, indent=2, ensure_ascii=False)}")
            
            # 检查业务状态（某些API使用success字段，某些使用code字段）
            if result.get('success') == False or (result.get('code') not in ['0', 0, '200', 200, None] and result.get('success') != True):
                error_msg = result.get('message', result.get('msg', '未知错误'))
                logger.error(f"业务逻辑错误: {error_msg}")
                return {
                    'success': False,
                    'error': f'业务逻辑错误: {error_msg}',
                    'data': None
                }
            
            devices = result.get('data', [])
            logger.info(f"✅ 设备列表查询成功，共 {len(devices)} 个设备")
            
            return {
                'success': True,
                'error': None,
                'data': devices
            }
            
        except Exception as e:
            logger.error(f"查询设备列表异常: {e}", exc_info=True)
            return {
                'success': False,
                'error': f'查询异常: {e}',
                'data': None
            }

    def query_device_attributes(self, product_infos: List[ProductMiotInfo]) -> Dict[str, Any]:
        """
        查询设备属性定义

        Args:
            product_infos: 产品MIOT信息列表

        Returns:
            查询结果
        """
        if not self.ensure_token_valid():
            return {
                'success': False,
                'error': '认证信息无效',
                'data': None
            }

        try:
            logger.info("开始查询设备属性定义...")

            # 构建请求体
            request_body = {
                'productMiotInfos': [info.to_dict() for info in product_infos]
            }

            logger.info(f"请求体: {json.dumps(request_body, indent=2, ensure_ascii=False)}")

            # API端点（从Java代码分析得出）
            api_url = "https://io.zx.tcljd.com/v1/dsltemplate/multi_identifier"

            # 请求头（参考Java代码中的拦截器）
            headers = {
                'accessToken': self.auth_info['access_token'],
                'platform': 'android',
                'appVersion': '5.0.2',
                'iotSdkVersion': '5.0.2'
            }

            logger.info(f"请求URL: {api_url}")
            logger.info(f"请求头: {headers}")

            # 发送请求
            response = self.session.post(
                api_url,
                json=request_body,
                headers=headers,
                timeout=15
            )

            logger.info(f"响应状态码: {response.status_code}")
            logger.info(f"响应内容: {response.text}")
            if response.status_code != 200:
                return {
                    'success': False,
                    'error': f'HTTP状态码错误: {response.status_code}',
                    'data': None
                }

            # 解析响应
            result = response.json()
            logger.info(f"响应内容: {json.dumps(result, indent=2, ensure_ascii=False)}")

            # 检查业务状态（某些API使用success字段，某些使用code字段）
            if result.get('success') == False or (result.get('code') not in ['0', 0, '200', 200, None] and result.get('success') != True):
                error_msg = result.get('message', result.get('msg', '未知错误'))
                logger.error(f"业务逻辑错误: {error_msg}")
                return {
                    'success': False,
                    'error': f'业务逻辑错误: {error_msg}',
                    'data': None
                }

            # 提取属性数据
            data = result.get('data', [])

            logger.info("✅ 设备属性查询成功")
            logger.info(f"返回产品数量: {len(data)}")

            # 打印详细的属性信息
            self._print_attribute_details(data)

            return {
                'success': True,
                'error': None,
                'data': data
            }

        except requests.exceptions.RequestException as e:
            logger.error(f"网络请求失败: {e}")
            return {
                'success': False,
                'error': f'网络请求失败: {e}',
                'data': None
            }
        except Exception as e:
            logger.error(f"查询设备属性异常: {e}", exc_info=True)
            return {
                'success': False,
                'error': f'查询异常: {e}',
                'data': None
            }

    def _print_attribute_details(self, data: List[Dict]):
        """打印属性详细信息"""
        print("\n" + "=" * 80)
        print("📋 设备属性详细信息")
        print("=" * 80)

        for product in data:
            product_key = product.get('productKey', '未知')
            print(f"\n📱 产品型号: {product_key}")

            properties = product.get('properties', [])
            if not properties:
                print("  ⚠️  无属性定义")
                continue

            print(f"  🔧 属性数量: {len(properties)}")

            for i, prop in enumerate(properties, 1):
                identifier = prop.get('identifier', '未知')
                data_type = prop.get('dataType', {})

                print(f"\n  {i}. 属性标识符: {identifier}")

                if data_type:
                    type_info = data_type.get('type', '未知')
                    specs = data_type.get('specs', {})

                    print(f"     数据类型: {type_info}")
                    print(f"     规格信息: {json.dumps(specs, indent=6, ensure_ascii=False)}")

                    # 根据不同类型显示规格信息
                    if specs:
                        if type_info == 'integer':
                            min_val = specs.get('min')
                            max_val = specs.get('max')
                            step = specs.get('step')
                            unit = specs.get('unit')

                            print(f"     范围: {min_val} ~ {max_val}")
                            if step:
                                print(f"     步长: {step}")
                            if unit:
                                print(f"     单位: {unit}")

        print("\n" + "=" * 80)


def demo_query_device_attributes():
    """演示设备属性查询"""
    print("=" * 80)
    print("🔍 TCL智能家电设备属性查询演示")
    print("=" * 80)

    # 创建查询客户端
    client = TCLDeviceAttributeClient()

    # 检查认证信息
    if not client.auth_info:
        print("❌ 未找到认证信息，请先运行登录程序获取认证信息")
        print("运行命令: python tcl_login_client.py")
        return

    print("✅ 认证信息加载成功")
    print(f"AccessToken: {client.auth_info['access_token'][:50]}...")
    print()

    # 首先查询设备列表
    print("📱 正在查询设备列表...")
    device_result = client.get_device_list()
    
    if not device_result['success']:
        print(f"❌ 查询设备列表失败: {device_result['error']}")
        return
    
    devices = device_result['data']
    print(f"✅ 找到 {len(devices)} 个设备\n")
    
    if not devices:
        print("❌ 设备列表为空，请先添加设备")
        return
    
    # 显示设备列表
    print("📋 设备列表:")
    for i, device in enumerate(devices, 1):
        device_id = device.get('deviceId', '未知')
        device_name = device.get('deviceName', '未知')
        product_key = device.get('productKey', '未知')
        is_online = device.get('isOnline', '0')
        status = '🟢在线' if is_online == '1' else '⚫离线'
        print(f"  {i}. [{status}] {device_name}")
        print(f"     设备ID: {device_id}")
        print(f"     产品型号: {product_key}")
    print()
    
    # 从设备列表中提取产品信息并查询属性
    # 方案：从设备的identifiers字段提取所有属性名（而不仅仅是modules）
    product_map = {}  # 使用dict去重，key=productKey, value=identifiers列表
    
    for device in devices:
        product_key = device.get('productKey')
        identifiers_list = device.get('identifiers', [])
        
        if product_key and identifiers_list:  # 只处理有identifiers的设备
            if product_key not in product_map:
                product_map[product_key] = set()
            
            # 从identifiers中提取所有identifier名称
            for item in identifiers_list:
                identifier = item.get('identifier')
                if identifier:
                    product_map[product_key].add(identifier)
    
    if not product_map:
        print("❌ 未找到带有identifiers的设备")
        return
    
    # 构建产品信息列表（按Java代码的方式设置type、version和identifiers）
    product_infos = [
        ProductMiotInfo(
            product_key=pk,
            identifiers=list(identifiers_set),  # 从modules提取的identifiers
            type="properties",  # 必需字段
            version="1.0"      # 必需字段
        )
        for pk, identifiers_set in product_map.items()
    ]
    
    print(f"📋 准备查询 {len(product_infos)} 个产品的属性定义...")
    for i, product in enumerate(product_infos, 1):
        print(f"  {i}. 产品型号: {product.product_key}")
    print()

    # 执行查询
    result = client.query_device_attributes(product_infos)

    if result['success']:
        print("✅ 查询成功！")
        print(f"查询到的产品数量: {len(result['data'])}")

        # 保存结果到文件
        try:
            with open('device_attributes.json', 'w', encoding='utf-8') as f:
                json.dump(result['data'], f, indent=2, ensure_ascii=False)
            print("💾 属性信息已保存到: device_attributes.json")
        except Exception as e:
            print(f"保存文件失败: {e}")

    else:
        print(f"❌ 查询失败: {result['error']}")

    print("\n" + "=" * 80)
    print("演示完成")
    print("=" * 80)


if __name__ == "__main__":
    demo_query_device_attributes()
