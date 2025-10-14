# tcl_home_unofficial

本插件在[ndwzy](https://github.com/ndwzy/tcl-ha) 的基础上，进行了一些修改， 可将TCL空调设备、TCL冰箱设备等接入HomeAssistant，理论上支持所有TCL能够被小程序或者APP控制的设备。

使用抓包工具抓到小程序登录时的account_id和refreshToken即可

感谢[banto6](https://github.com/banto6/haier)提供的参考
感谢[ndwzy](https://github.com/ndwzy/tcl-ha)的贡献

## 已支持实体
- Switch
- Number
- Select
- Sensor
- CLIMATE
## 安装

方法1：下载并复制`custom_components/tcl_home_unofficial`文件夹到HomeAssistant根目录下的`custom_components`文件夹即可完成安装

方法2：已经安装了HACS，可以点击按钮快速安装 [![通过HACS添加集成](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=forrestsocool&repository=tcl-hass&category=integration)

## 配置

配置 > 设备与服务 >  集成 >  添加集成 > 搜索`tcl`

或者点击: [![添加集成](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start?domain=tcl_home_unofficial)


## 调试
在`configuration.yaml`中加入以下配置来打开调试日志。

```yaml
logger:
  default: warn
  logs:
    custom_components.tcl_home_unofficial: debug
```
