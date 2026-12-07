#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
package_dir=$script_dir
if [ ! -f "$package_dir/package_agent.py" ] || [ ! -f "$package_dir/specialized-agent-package/manifest.yaml" ]; then
    package_dir=$(pwd)
fi
if [ ! -f "$package_dir/package_agent.py" ] || [ ! -f "$package_dir/specialized-agent-package/manifest.yaml" ]; then
    printf '%s\n' '无法找到打包源码。请进入 FormDesignerAgent 仓库根目录，再运行此脚本。' >&2
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' '找不到 python3。请安装 Python 3 并将其加入 PATH。' >&2
    exit 127
fi
exec python3 -B "$package_dir/package_agent.py" "$@"
