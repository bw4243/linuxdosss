@echo off
echo ========================================
echo 安装基础依赖
echo ========================================
echo.

echo 使用清华大学镜像源...
pip install -r requirements-basic.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

echo.
echo ========================================
echo 基础依赖安装完成！
echo ========================================
echo.
pause
