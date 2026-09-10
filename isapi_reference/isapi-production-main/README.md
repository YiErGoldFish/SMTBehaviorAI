# ISAPI demo模块框架
## !!!本DEMO工程**仅供开发者参考**，方便快速熟悉调用逻辑，不保证工程的稳定性与内容正确性，请自行测试保证您的程序代码的逻辑正确性!
## demo工程使用说明
基于springboot项目搭建的java语言isapi示例demo， 基于bs架构搭建

启动类： com.isapi.isapi_java_demo.IsapiJavaDemoApplication.main
启动占用端口： 默认为 8808 (可以在 application.properties 中修改 server.port 端口值)
启动之后的所有调用url入口在IsapiDemoController中可以查看。

## 工程目录结构说明
com.isapi.isapi_java_demo.controller.IsapiDemoController 
包含示例代码功能所有的演示功能说明与调用入口;
### output 存放输出文件
包括接收到的设备报警事件报文、图片等
### 控制层 com.isapi.isapi_java_demo.controller
主要的demo入口功能示例代码 com.isapi.isapi_java_demo.controller.IsapiDemoController
## 示例功能说明
### 工具类 com.isapi.isapi_java_demo.utils
#### 大文件的摘要认证下发工具 utils.CustomDigestCallUtil
包含功能点： 
- 读取本地文件并构建http摘要认证表单发起调用
### 基础功能
#### ISAPI布防demo示例 function.basic.AlarmGuardDemo 
包含功能点:
1. f0001: 开启设备布防;
2. f0002: 关闭设备布防;
3. f0003: 开启设备订阅(demo仅演示一个event的订阅逻辑);
4. f0004: 关闭设备订阅;
#### 监听demo示例 function.basic.AlarmListenDemo
> 监听端口默认为 9999 (可以在 application.properties 中修改 custom.isapi.listen.port 端口值)
1. f0031: 开启监听;
2. f0032: 关闭监听;