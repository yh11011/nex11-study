# CTF 隔離練習

使用 gVisor runsc（本機 arm64，已做 hello-world 驗證），建立自行審查的工具 image，絕不執行上游 Dockerfile / compose。舊 run.py 僅允許 smolder-alexandria 與 oracle-down；Learning Path 另沿用 run_verified.py 的固定摘要映像清單，涵蓋 13 個已驗證本機服務。

```sh
docker build -t study-ctf-tools:1 sandbox
python3 sandbox/run.py smolder-alexandria --port 18700
python3 sandbox/run.py oracle-down --port 18701
# 另一個本機終端，以自己的 SSH 主機別名轉發：
ssh -N -L 18700:127.0.0.1:18700 <SSH_HOST>
# 瀏覽 http://127.0.0.1:18700
# Crypto 使用同樣方式轉發 18701，再 nc 127.0.0.1 18701
```

服務由無外網容器內執行，主機 proxy 只聽 127.0.0.1，透過 docker exec 的 stdin/stdout 傳送連線；容器無路由可存取主機或其他服務。Docker socket 不掛載，正式 auth 金鑰與 Vault 不掛載；唯一 readonly bind 是該題 infra 目錄。user 65534、drop ALL capabilities、no-new-privileges、readonly root、512 MB、1 CPU、64 PIDs、/tmp 64 MB、90 分鐘自動停止。重新啟動即重置。

離線題：`python3 sandbox/offline.py <item_id>`；僅複製清單內參賽附件，不提供解答目錄。附件在 /challenge、工作區 /tmp（128 MB），退出即清除。工具內有 Python、file、strings、Flask、PyCryptodome。沒有完整 reverse engineering 桌面或 x86 動態執行環境。

ARM 主機不能保證 x86 題目相容；kernel 題和未審查服務保持「需個別驗證」。gVisor 有 syscall 相容性限制，不等於每個 CTF 都可直接啟動。請勿為了相容性改成 privileged、host network、掛載 docker.sock 或直接執行於主機。

CTF Learning Path 的既有題庫擁有者可透過 Start／Reset／Stop 管理已驗證映像，API 不接受任意 command／image；一般無題庫權限的登入者無法操作。loopback relay 由 runtime manager 配置動態埠，每人同時一題，90 分鐘自動清理。遠端使用者仍需既有 SSH 管理權做 localhost 轉發，不新增公網題目代理。詳見 [Learning Path](../docs/CTF_LEARNING_PATH.md)。pytest.ini 限制測試只搜尋 tests/，避免收集題庫內上游測試程式。

安裝依官方文件 https://gvisor.dev/docs/user_guide/install/，下載 arm64 release tar 並驗證 SHA512，runsc install 後 reload Docker，未重新啟動既有容器。安裝會合併新增 runtime，不改預設 runc。還原可以移除新增 runsc runtime，既有服務使用原本 runc。
