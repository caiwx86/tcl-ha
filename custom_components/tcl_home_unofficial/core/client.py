import asyncio
import json
import logging
import random
import ssl
import threading
import time
import uuid
from typing import List

import paho.mqtt.client as mqtt
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util.ssl import client_context
from .device import TclDevice
from .event import EVENT_DEVICE_DATA_CHANGED, EVENT_GATEWAY_STATUS_CHANGED
from .event import fire_event

_LOGGER = logging.getLogger(__name__)

APP_ID = '55141607047147220'
APP_TENANT_ID = 'tcl'
APP_PLATFORM_ID = '16'
APP_SECRET = '48980a392dc2078cbda5b3035a084a7bcee34a69cace18baa715e61d790b01d4'
APP_THIRD_PARTY = 'wxed3f11c6ee178737'
APP_VERSION = '2.7.33'
APP_UUID = 'TCL+'
APP_PLATFORM_TYPE = 'MemberMiniProgram'
APP_ENCRYPT_VERSION = '2.0'

REFRESH_TOKEN_API = 'https://cn.account.tcl.com/auth/auth/refershToken'
GET_USER_INFO_API = 'https://cn.account.tcl.com/user/user/getUserInfoByToken'
GET_DEVICES_API = 'https://io.zx.tcljd.com/v1/tclplus/weChat/user/user_devices'
GET_MQTT_CONFIG_API = 'https://io.zx.tcljd.com/v1/auth/service/loadBalance'
CONTROIL_DEVICE_API = 'https://io.zx.tcljd.com/v1/control/property/{deviceId}'
DEVICE_STATUS_API = 'https://io.zx.tcljd.com/v1/thing/status'
GET_DIGITAL_MODEL_API = 'https://io.zx.tcljd.com/v1/tclplus/panel/rn-panel-config'
GET_DEVICE_ATTRIBUTES_API = 'https://io.zx.tcljd.com/v1/dsltemplate/multi_identifier'
GET_USER_DEVICES_API = 'https://io.zx.tcljd.com/v1/tclplus/user/user_devices'


def random_str(length: int = 32) -> str:
    return ''.join(random.choice('abcdef1234567890') for _ in range(length))


class TokenInfo:

    def __init__(self, token: str, refresh_token: str):
        self._token = token
        self._refresh_token = refresh_token

    @property
    def token(self) -> str:
        return self._token

    @property
    def refresh_token(self) -> str:
        return self._refresh_token


class TclClientException(Exception):
    pass


class TclClient:

    def __init__(self, hass: HomeAssistant, accountId: str, token: str):
        self._account_id = accountId
        self._token = token
        self._hass = hass
        self._session = async_get_clientsession(hass)
        # 预创建 SSLContext 对象
        self.ssl_context = None  # 初始化为 None

    @property
    def getToken(self):
        return self._token

    @property
    def getSession(self):
        return self._session

    @property
    def hass(self):
        return self._hass

    async def initialize(self):
        """异步初始化 SSLContext"""
        self.ssl_context = await self._create_ssl_context()

    async def _create_ssl_context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS)
        context.verify_mode = ssl.CERT_REQUIRED
        await self.hass.async_add_executor_job(context.load_default_certs)
        return context

    async def refresh_token(self, refresh_token: str) -> TokenInfo:
        """
        刷新token
        :return:
        """
        api_url = REFRESH_TOKEN_API + '?appId=' + APP_ID + '&accountId=' + self._account_id + '&tenantId=' + APP_TENANT_ID + '&appSecret=' + APP_SECRET

        api_headers = {
            "Host": "cn.account.tcl.com",
            "Content-Type": "application/json;charset=UTF-8",
            "t-platform-type": "iOS",
            "TCL-Authorization": self._token,
            "token": self._token,
            "EncryptVersion": APP_ENCRYPT_VERSION,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "TCLPlus/2.6.1 (iPhone; iOS 15.4.1; Scale/3.00)",
            "Encrypt": "false",
            "refreshToken": refresh_token
        }

        async with self._session.get(url=api_url, headers=api_headers) as response:
            token_info = await response.json()
            if 'accessToken' in token_info:
                return TokenInfo(
                    token_info['accessToken'],
                    token_info['refreshToken']
                )
            else:
                raise TclClientException('接口返回异常: ' + str(token_info))

    async def get_user_info(self) -> dict:
        """
        根据token获取用户信息
        :return:
        """
        api_url = GET_USER_INFO_API + '?appId=' + APP_ID + '&tenantId=' + APP_TENANT_ID + '&appSecret=' + APP_SECRET

        api_headers = {
            "Host": "cn.account.tcl.com",
            "TCL-Authorization": self._token,
            "xweb_xhr": "1",
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "t-platform-type": APP_PLATFORM_TYPE,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }
        async with self._session.get(url=api_url, headers=api_headers) as response:
            content = await response.json(content_type=None)
            if 'FAILED' in content['status']:
                raise TclClientException('Error getting user info, error: {}'.format(content['failCause']))
            userinfo = content['data']
            return {
                'accountId': userinfo['accountId'],
                'mobile': userinfo['phone'],
                'username': userinfo['username']
            }

    async def get_mqtt_config(self) -> List[TclDevice]:
        """
        获取设备列表
        """
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            "xweb_xhr": "1",
            "miniGramSetup": "1",
            "t-platform-type": APP_PLATFORM_TYPE,
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }
        async with self._session.get(url=GET_MQTT_CONFIG_API, headers=api_headers) as response:
            content = await response.json(content_type=None)
            self._assert_response_successful(content)
            return content['data']

    async def get_devices(self) -> List[TclDevice]:
        """
        获取设备列表
        """
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            "xweb_xhr": "1",
            "miniGramSetup": "1",
            "t-platform-type": APP_PLATFORM_TYPE,
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }
        async with self._session.get(url=GET_DEVICES_API, headers=api_headers) as response:
            content = await response.json(content_type=None)
            self._assert_response_successful(content)

            devices = []
            for raw in content['data']:
                _LOGGER.debug('Device Info: {}'.format(raw))
                device = TclDevice(self, raw)
                # 暂时只支持微信小程序可控制设备
                if device.is_control == "1":
                    await device.async_init(app_channel=False)
                    devices.append(device)
                else:
                    await device.async_init(app_channel=True)
                    devices.append(device)
                # 后续若需支持其他设备需要适配APP下载的设备的配置包.zip文件，若有需要可自行扩充
            return devices

    async def get_digital_model(self, productKey: str) -> list:
        """
        获取设备attributes
        :param deviceId:
        :return:
        """
        api_url = GET_DIGITAL_MODEL_API + '?productKey=' + productKey

        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
            "xweb_xhr": "1",
            "miniGramSetup": "1",
            "t-platform-type": APP_PLATFORM_TYPE,
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }
        async with self._session.get(url=api_url, headers=api_headers) as response:
            content = await response.json(content_type=None)
            self._assert_response_successful(content)
            if 'pages' not in content['data']:
                if 'home' not in content['data']['pages']:
                    _LOGGER.warning("Device {} get digital model fail. response: {}".format(
                        productKey,
                        json.dumps(content, ensure_ascii=False)
                    ))
                    return []
            _LOGGER.debug("Device {} get digital model successful. response: {}".format(
                productKey,
                json.dumps(content, ensure_ascii=False)
            ))
            return content['data']['pages']['home']

    async def get_digital_model_from_cache(self, device: TclDevice) -> list:
        """
        尝试从缓存中获取设备attributes，若获取失败则自动从远程获取并保存到缓存中
        :param device:
        :return:
        """
        store = Store(self._hass, 1, 'tcl/device_{}.json'.format(device.id))
        cache = None
        try:
            cache = await store.async_load()
            if isinstance(cache, str):
                raise RuntimeError('cache is invalid')
        except Exception:
            _LOGGER.warning("Device {} cache is invalid".format(device.id))
            await store.async_remove()
            cache = None

        if cache:
            _LOGGER.info("Device {} get digital model from cache successful".format(device.id))
            return cache['attributes']

        _LOGGER.info("Device {} get digital model from cache fail, attempt to obtain remotely".format(device.id))
        attributes = await self.get_digital_model(device.product_key)
        await store.async_save({
            'device': {
                'name': device.name,
                'type': device.type,
                'product_key': device.product_key,
                'is_online': device.is_online,
                'is_control': device.is_control
            },
            'attributes': attributes
        })

        return attributes

    async def get_user_devices_with_identifiers(self) -> dict:
        """
        获取用户设备列表（包含identifiers信息，用于APP通道）
        :return: 设备字典 {device_id: {device_info}}
        """
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "platform": "android",
            "appVersion": "5.0.2",
            "iotSdkVersion": "5.0.2"
        }

        try:
            async with self._session.get(url=GET_USER_DEVICES_API, headers=api_headers) as response:
                content = await response.json(content_type=None)
                
                if response.status != 200:
                    _LOGGER.error("Get user devices for app channel failed - Status: {}".format(response.status))
                    return {}
                
                # 检查业务状态
                if content.get('success') == False or (content.get('code') not in ['0', 0, '200', 200, None] and content.get('success') != True):
                    _LOGGER.error("Get user devices for app channel failed - {}".format(content.get('message', 'Unknown error')))
                    return {}
                
                devices_data = content.get('data', [])
                # 构建设备ID到设备信息的映射
                devices_map = {}
                for device_info in devices_data:
                    device_id = device_info.get('deviceId')
                    if device_id:
                        devices_map[device_id] = device_info
                
                _LOGGER.debug("Got {} devices with identifiers from app channel API".format(len(devices_map)))
                return devices_map
        except Exception as e:
            _LOGGER.exception("Get user devices for app channel exception: {}".format(str(e)))
            return {}

    async def get_device_attributes_from_app_channel(self, device: 'TclDevice') -> list:
        """
        通过APP通道获取设备属性（使用multi_identifier API）
        适用于微信小程序不支持的设备（device.is_control == "0"）
        :param device: 设备对象
        :return: 属性列表
        """
        # 先获取设备的identifiers信息
        _LOGGER.debug("Device {} fetching identifiers from user devices API".format(device.id))
        
        # 获取带identifiers的设备列表
        devices_map = await self.get_user_devices_with_identifiers()
        device_info = devices_map.get(device.id)
        
        if not device_info:
            _LOGGER.warning("Device {} not found in user devices API".format(device.id))
            return []
        
        identifiers_list = device_info.get('identifiers', [])
        _LOGGER.debug("Device {} has {} identifiers: {}".format(
            device.id, 
            len(identifiers_list),
            json.dumps(identifiers_list[:5] if len(identifiers_list) > 5 else identifiers_list, ensure_ascii=False)
        ))
        
        # 提取identifier名称列表
        identifier_names = []
        for item in identifiers_list:
            identifier = item.get('identifier')
            if identifier:
                identifier_names.append(identifier)
        
        if not identifier_names:
            _LOGGER.warning("Device {} has no valid identifiers, querying all properties".format(device.id))
        
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "platform": "android",
            "appVersion": "5.0.2",
            "iotSdkVersion": "5.0.2",
            "Content-Type": "application/json"
        }

        # 构建请求体，如果有identifiers则包含，否则查询所有属性
        product_info = {
            'productKey': device.product_key,
            'type': 'properties',
            'version': '1.0'
        }
        
        # 只有当有identifiers时才添加该字段
        if identifier_names:
            product_info['identifiers'] = identifier_names
        
        request_body = {
            'productMiotInfos': [product_info]
        }

        _LOGGER.debug("Device {} app channel request - URL: {}".format(device.id, GET_DEVICE_ATTRIBUTES_API))
        _LOGGER.debug("Device {} app channel request - Headers: {}".format(device.id, {k: v if k != 'accessToken' else v[:20]+'...' for k, v in api_headers.items()}))
        _LOGGER.debug("Device {} app channel request - Body: {}".format(device.id, json.dumps(request_body, ensure_ascii=False)))

        try:
            async with self._session.post(url=GET_DEVICE_ATTRIBUTES_API, headers=api_headers, json=request_body) as response:
                _LOGGER.debug("Device {} app channel response - Status: {}".format(device.id, response.status))
                
                response_text = await response.text()
                _LOGGER.debug("Device {} app channel response - Raw text: {}".format(device.id, response_text))
                
                try:
                    content = json.loads(response_text)
                except json.JSONDecodeError as je:
                    _LOGGER.error("Device {} app channel response JSON decode error: {}".format(device.id, str(je)))
                    return []
                
                _LOGGER.debug("Device {} app channel response - Parsed JSON: {}".format(device.id, json.dumps(content, ensure_ascii=False)))
                
                # 检查响应状态
                if response.status != 200:
                    _LOGGER.error("Device {} app channel HTTP error - Status: {}, Content: {}".format(
                        device.id, response.status, content
                    ))
                    return []
                
                self._assert_response_successful(content)
                
                data = content.get('data', [])
                if not data or len(data) == 0:
                    _LOGGER.warning("Device {} app channel fail - Response structure: success={}, code={}, message={}, data={}".format(
                        device.id,
                        content.get('success'),
                        content.get('code'),
                        content.get('message'),
                        data
                    ))
                    return []
                
                # 提取第一个产品的属性列表
                properties = data[0].get('properties', [])
                _LOGGER.info("Device {} app channel successful - {} attributes fetched".format(
                    device.id,
                    len(properties)
                ))
                _LOGGER.debug("Device {} app channel attributes sample: {}".format(
                    device.id, 
                    json.dumps(properties[:3] if len(properties) > 3 else properties, ensure_ascii=False)
                ))
                return properties
        except Exception as e:
            _LOGGER.exception("Device {} app channel exception: {}".format(device.id, str(e)))
            return []

    async def get_device_snapshot_data(self, deviceId: str) -> dict:
        """
        获取指定设备最新的属性数据
        :param deviceId:
        :return:
        """
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": self._token,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/json;charset=UTF-8",
            "xweb_xhr": "1",
            "miniGramSetup": "1",
            "t-platform-type": APP_PLATFORM_TYPE,
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }

        api_body = {"deviceId": deviceId}
        async with self._session.post(url=DEVICE_STATUS_API, headers=api_headers, json=api_body) as response:
            content = await response.json(content_type=None)
            self._assert_response_successful(content)
            if 'status' not in content['data']:
                _LOGGER.warning("Device {} get digital snapshot data fail. response: {}".format(
                    deviceId,
                    json.dumps(content, ensure_ascii=False)
                ))
                return {}
            _LOGGER.debug("Device {} get digital snapshot data success. response: {}".format(
                    deviceId,
                    json.dumps(content, ensure_ascii=False)
                ))
            return content['data']['status']

    async def listen_devices(self, targetDevices: List[TclDevice], signal: threading.Event):
        """
        监听设备数据变化（使用MQTT协议）
        """
        process_id = str(uuid.uuid4())
        self._hass.data['current_listen_devices_process_id'] = process_id
        mqtt_config = await self.get_mqtt_config()
        # MQTT配置
        MQTT_HOST = "iotws-prod.tcliot.com"
        MQTT_PORT = 443
        USER_ID = mqtt_config['userId']
        ACCESS_TOKEN = self._token
        DEVICE_LIST = [{'deviceId': device.id, 'productKey': device.product_key} for device in targetDevices]

        # 生成clientId
        random_str = str(random.randint(1000, 9999))
        timestamp = str(int(time.time() * 1000))
        CLIENT_ID = f"{USER_ID}@miniprogram@{random_str}{timestamp}"

        # 创建MQTT客户端
        client = mqtt.Client(client_id=CLIENT_ID,
                             clean_session=True,
                             protocol=mqtt.MQTTv311,
                             transport="websockets")

        # 设置认证信息
        client.username_pw_set(username=USER_ID, password=ACCESS_TOKEN)

        # 设置TLS/SSL
        if self.ssl_context is None:
            await self.initialize()
        await self.hass.async_add_executor_job(
            client.tls_set_context,
            self.ssl_context
        )

        # 设置WebSocket路径和自动重连
        client.ws_set_options(path="/mqtt")
        client.reconnect_delay_set(min_delay=1, max_delay=30)

        # 回调函数定义（保持不变）
        def on_connect(client, userdata, flags, rc):
            _LOGGER.info(f"MQTT连接结果: {rc}")
            if rc == 0:
                _LOGGER.info("成功连接到MQTT服务器")
                # 订阅所有设备的状态
                for device in DEVICE_LIST:
                    device_id = device['deviceId']
                    product_key = device['productKey']
                    # 订阅设备属性状态
                    property_topic = f"/sys/{product_key}/{device_id}/thing/event/property/post"
                    client.subscribe(property_topic, qos=1)
                    _LOGGER.debug(f"已订阅设备属性主题: {property_topic}")

                    # 订阅设备上下线状态
                    status_topic = f"/sys/{product_key}/{device_id}/thing/event/+"
                    client.subscribe(status_topic, qos=1)
                    _LOGGER.debug(f"已订阅设备状态主题: {status_topic}")

                fire_event(self._hass, EVENT_GATEWAY_STATUS_CHANGED, {
                    'status': True
                })

        def on_message(client, userdata,msg):
            _LOGGER.debug(f"收到消息 主题:{msg.topic} 内容:{msg.payload.decode()}")

            # 处理不同类型的消息
            try:
                payload = json.loads(msg.payload.decode())

                # 处理设备属性消息
                if "/thing/event/property/post" in msg.topic:
                    # 从主题中提取设备ID
                    parts = msg.topic.split('/')
                    if len(parts) >= 4:
                        device_id = parts[3]
                        _LOGGER.warning(f"设备 {device_id} 属性更新: {payload}")

                        # 提取属性值
                        if "params" in payload:
                            attributes = {}
                            for key, value in payload["params"].items():
                                attributes[key] = value['value']

                            # 触发设备数据变化事件
                            fire_event(self._hass, EVENT_DEVICE_DATA_CHANGED, {
                                'deviceId': device_id,
                                'attributes': attributes
                            })

                # 处理设备事件消息
                elif "/thing/event/pushnotice" in msg.topic:
                    if "params" in payload and "value" in payload["params"]:
                        event_value = payload["params"]["value"]

                        # 处理设备上下线事件
                        if "status" in event_value:
                            device_id = event_value.get("deviceId", "未知设备")
                            status = event_value["status"]
                            _LOGGER.info(f"设备 {device_id} 状态变更: {status}")
            except json.JSONDecodeError:
                _LOGGER.error(f"消息格式错误: {msg.payload.decode()}")
            except Exception as e:
                _LOGGER.exception(f"处理消息时出错: {e}")

        def on_disconnect(client, userdata, rc):
            _LOGGER.info(f"断开连接，状态码: {rc}")
            if rc != 0:
                _LOGGER.warning("意外断开连接")
                if process_id == self._hass.data['current_listen_devices_process_id']:
                    fire_event(self._hass, EVENT_GATEWAY_STATUS_CHANGED, {
                        'status': False
                    })

        # 设置回调函数
        client.on_connect = on_connect
        client.on_message = on_message
        client.on_disconnect = on_disconnect

        try:
            # 连接MQTT服务器
            _LOGGER.info("正在连接到MQTT服务器...")
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)

            # 开始网络循环
            client.loop_start()

            # 保持程序运行，直到收到停止信号
            while not signal.is_set():
                await asyncio.sleep(1)

        except Exception as e:
            _LOGGER.exception(f"MQTT连接发生错误: {e}")
        finally:
            # 清理资源
            client.loop_stop()
            client.disconnect()
            if process_id == self._hass.data['current_listen_devices_process_id']:
                fire_event(self._hass, EVENT_GATEWAY_STATUS_CHANGED, {
                    'status': False
                })
            else:
                _LOGGER.debug('process_id not match, skip...')

            _LOGGER.info('listen device stopped.')

    @staticmethod
    async def send_command(session, token, deviceId: str, attributes: dict):
        api_url = CONTROIL_DEVICE_API.format(deviceId=deviceId)
        api_headers = {
            "Host": "io.zx.tcljd.com",
            "accessToken": token,
            "t-app-version": APP_VERSION,
            "t-store-uuid": APP_UUID,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13)XWEB/13639",
            "Content-Type": "application/json;charset=UTF-8",
            "xweb_xhr": "1",
            "miniGramSetup": "1",
            "t-platform-type": APP_PLATFORM_TYPE,
            "Referer": "https://servicewechat.com/wxed3f11c6ee178737/243/page-frame.html"
        }
        r = str(int(random.random() * 1e5))
        i = str(int(time.time() * 1000))
        params = []
        for key, value in attributes.items():
            attr = {}
            attr[str(key)] = value
            params.append(attr)
        api_body = {
            "msgId": f"miniprogram_{r}_{i}",
            "source": "miniprogram",
            "version": "3.0.0",
            "params": params
        }
        async with session.post(url=api_url, headers=api_headers, json=api_body) as response:
            content = await response.json(content_type=None)
            if 'traceId' in content and content['code'] != '200':
                raise TclClientException('接口返回异常: ' + content['message'])

    @staticmethod
    def _assert_response_successful(resp):
        if 'traceId' in resp and resp['code'] != '200':
            raise TclClientException('接口返回异常: ' + resp['message'])
