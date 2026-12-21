# RUNBOOK-GPU.md — คู่มือวันเช่า GPU แทร็ก B (ข้อ 4 ShopSnap)

เอกสารนี้เป็นของผู้ทำ (ไม่ใช่เอกสารส่งตรวจ) · ใช้ค่าตัวแทน `<...>` แทนความลับเสมอ ห้ามเขียนค่าจริงลงไฟล์นี้

| ค่า | ของแทร็ก B |
|---|---|
| เลขผู้สอบ / examinee | `75b` |
| nonce | `7fhuqxvpywzk` |
| ป้ายเครื่อง / tag / label | `hw-75b-7fhuqx` |
| SEED | `3656741202` |
| repo | `cwn-id75-track-b` (owner `NattaponSbn`) |
| token (fine-grained) | ชื่อ `75b` · อายุ 7 วัน · repo เดียว · Contents: Read and write |

> **สถานะ:** โค้ดฝั่ง GPU (`ai/train`, `ai/serve`, `ai/eval`, `ai/loadgen`) ผ่านเฉพาะเทสต์หน่วย stub (`--smoke`) และ fake server (SSE) **ยังไม่เคยรันบน GPU จริง** — ความเสี่ยงสูงสุดของแทร็ก B: เวอร์ชัน `transformers`/`peft`/`vllm` ที่รองรับ Qwen3-VL · การเปิด LoRA ใน vLLM · `conf_pct` จาก logprobs

---

## 0. เตรียมบนเครื่องเรา (ทำก่อนเช่า · ไม่เสียเงิน)

- [ ] เครดิต Vast.ai ≥ $10 · สร้าง API key ที่ https://console.vast.ai/manage-keys/ · `vastai set api-key <KEY>` · `vastai show user` เห็นยอดเงิน
- [ ] SSH key: `vastai create ssh-key ~/.ssh/id_ed25519.pub` (ทำก่อนสร้าง instance)
- [ ] `.env` บนเครื่องเรา (นอก repo หรืออยู่ใน `.gitignore`): `HF_TOKEN` · `GH_EVIDENCE_TOKEN` · `AI_API_KEY` (ตั้งเอง สุ่มยาว ใช้เป็น Bearer ระหว่างเว็บ ↔ NGINX)
- [ ] ติดตั้ง `ffmpeg`, `playwright` (`pip install playwright && playwright install chromium`), `gh` (ล็อกอินแล้ว)
- [ ] ผู้สอนแจกชุดวัดผลลับแล้ว: แตก `t0_kit/hidden_eval/hidden_eval_p04_shopsnap.zip` ได้โฟลเดอร์ `hidden_eval/` (มี `manifest.csv`) · ตรวจ `shasum -a 256 t0_kit/recorder.py` = `954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a` และห้ามแก้ไฟล์
- [ ] **Playwright storage state ของ Vast.ai**: ล็อกอิน Vast.ai ด้วยตัวเอง 1 ครั้งแล้วบันทึก state เก็บ **นอก repo** (ห้าม commit · ห้ามคัดลอกขึ้นเครื่องเช่า)
- [ ] สร้าง branch `evidence-live` (orphan) แล้ว push 1 ครั้ง:

```bash
cd cwn-id75-track-b
git switch --orphan evidence-live
mkdir -p evidence/live && echo "hw-75b-7fhuqx" > evidence/live/TAG
git add evidence/live/TAG && git commit -m "evidence-live: init" && git push -u origin evidence-live
git switch main
```
- [ ] สร้าง fine-grained token: GitHub → Settings → Developer settings → Fine-grained tokens → ชื่อ `75b` · 7 วัน · Only select repositories = `cwn-id75-track-b` · Contents = Read and write → คัดลอกค่าไปใส่ `.env` (`GH_EVIDENCE_TOKEN`)

### ซ้อมก่อนเช่า (สำคัญที่สุด)
```bash
cd hw/app
python3 -m pytest -q ai mock-ai dashboard scripts          # ต้องผ่านทั้งหมด
python3 ai/train/prepare_data.py --smoke                  # ข้อมูลสังเคราะห์ ไม่ใช้เครือข่าย
python3 ai/train/train_lora.py --smoke --results-dir /tmp/hwsmoke   # สร้างไฟล์ผลครบ (CPU · โมเดลจิ๋ว stub)
bash ai/serve/serve_vllm.sh cmd gpu0                       # พิมพ์คำสั่ง vllm ที่จะรัน (ไม่ต้องมี GPU)
bash ai/serve/cluster.sh conftest all                       # nginx -t ของทั้ง 3 conf (ต้องมี nginx)
```
**สิ่งที่ซ้อมไม่ได้บนเครื่องเรา:** LoRA บน Qwen3-VL จริง · vLLM + logprobs + LoRA · 2 GPU · NGINX บนเครื่องเช่า เจอปัญหาตอนเช่าจริงให้แก้ที่เครื่องนั้นแล้วบันทึกว่าแก้อะไร (จะเป็น commit บน `main` หลังลบเครื่อง ห้ามแก้ไฟล์ใน `results/`)

---

## 1. เช่าเครื่อง (เริ่มนาฬิกาค่าใช้จ่าย)

เป้าหมาย: **2 GPU รุ่นเดียวกัน** · 2× RTX 4090 ราว $0.9/ชม. (VRAM ≥ 24 GB ต่อใบ) · ตั้งเพดานราคา · disk ≥ 40 GB

```bash
vastai search offers 'num_gpus=2 gpu_name=RTX_4090 reliability>0.97 direct_port_count>=2 rentable=true verified=true dph_total<=1.2 disk_space>=60' -o 'dph_total'
vastai create instance <OFFER_ID> --image pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime \
  --disk 40 --ssh --direct --label hw-75b-7fhuqx --env '-p 8080:8080'
vastai show instance <ID> --raw      # รอ actual_status = running
vastai ssh-url <ID>
```
- label **ต้องเป็น** `hw-75b-7fhuqx` (K2)
- **อย่าใช้ image `vastai/pytorch`** (CUDA Error 804 บน GeForce) · ใช้ `pytorch/pytorch:*-cuda12.x-cudnn9-runtime`
- ราคา `dph_total` ยังไม่รวม disk ที่ขอเพิ่ม · เผื่องบ 10–15% สำหรับเครื่องที่เปิดไม่ขึ้น (ลบทิ้งแล้วแยกแถวใน `cost.md`)
- การเปิดพอร์ต 8080 ออกอินเทอร์เน็ตใน Vast.ai (`-p 8080:8080` / direct port) **ผมยังไม่ได้ทดสอบ** ตรวจพอร์ตที่ถูก map จริงด้วย `vastai show instance <ID> --raw` (ดูช่อง ports) ถ้ามี 8080 เข้าได้เฉพาะ `ssh -L` ให้ใช้ tunnel แทนสำหรับ `AI_BASE_URL`
- แทร็ก B: `pip install vllm` ดึง `transformers` รุ่น 5 มาด้วย โค้ดอ้างอิง LAB 2/3 ต้องใช้ `warmup_steps` (ไม่ใช่ `warmup_ratio`) และห้ามตั้ง `HF_HUB_OFFLINE=1` ตอนเทรน (ตรวจใน `train_lora.py` แล้ว แต่ยังไม่ได้รันจริง) · process `VLLM::EngineCore` ค้างได้หลังปิด vLLM ตรวจ `nvidia-smi` ว่า GPU ว่างก่อนเทรนและก่อนเปิดแบบถัดไป
- บนเครื่อง:
```bash
nvidia-smi -L                                   # ต้องเห็น 2 ใบ
python3 -c "import torch;print(torch.cuda.is_available(), torch.cuda.device_count())"   # True 2
apt-get update && apt-get install -y nginx ffmpeg git unzip
```
- ถ้า `torch.cuda.is_available()` ไม่ใช่ `True 2` **ห้ามเริ่มช่วง train** ลบเครื่องแล้วเช่าใหม่

เก็บ `vast_instance_start.json`: `vastai show instance <ID> --raw` แล้ว **ลบฟิลด์** `extra_env` · `jupyter_token` · `onstart` · `ssh_key` ก่อนบันทึก

## 2. เปิด recorder เป็นงานแรก (ก่อนทำอย่างอื่นทุกอย่าง)

```bash
# บนเครื่องเช่า
export NONCE=7fhuqxvpywzk
export GH_EVIDENCE_TOKEN=github_pat_...          # พิมพ์ใน shell เท่านั้น ห้ามเขียนลงไฟล์
git clone --branch evidence-live --single-branch \
  https://x-access-token:${GH_EVIDENCE_TOKEN}@github.com/NattaponSbn/cwn-id75-track-b.git ~/evidence
mkdir -p ~/hw/results && echo setup > ~/hw/PHASE
# อัปโหลด recorder.py (ไฟล์เดิมของผู้สอน) จากเครื่องเรา: scp -P <port> t0_kit/recorder.py root@<host>:~/
nohup python3 recorder.py --nonce "$NONCE" --examinee 75b \
  --repo ~/evidence --watch ~/hw/results --phase-file ~/hw/PHASE > ~/recorder.log 2>&1 &
echo $! > ~/recorder.pid
```
- วาง `vast_instance_start.json` ที่ `~/evidence/evidence/live/`
- ตรวจ `tail ~/recorder.log` ว่า push สำเร็จ และเปิดดู `evidence-live` บน GitHub ว่ามี heartbeat
- **recorder ต้องรันต่อเนื่องจนจบ** · ห้าม push `evidence-live` จากเครื่องเราจนกว่าจะถึงขั้น 9 · ห้าม force push

## 3. ขึ้นโค้ดและข้อมูล (phase `setup`)

```bash
# เครื่องเรา -> เครื่องเช่า (โค้ด ไม่รวมความลับ) และชุดวัดผลลับ
scp -P <port> -r hw/app root@<host>:~/app
scp -P <port> t0_kit/hidden_eval/hidden_eval_p04_shopsnap.zip root@<host>:~/
# บนเครื่องเช่า
cd ~ && unzip -q hidden_eval_p04_shopsnap.zip          # ได้ ~/hidden_eval/ + manifest.csv (200 ภาพ 60x80)
cd ~/app && pip install -r ai/train/requirements.txt -r ai/serve/requirements.txt
export HW_HOME=~/hw HF_TOKEN=<TOKEN>
echo setup > ~/hw/PHASE
python3 ai/train/prepare_data.py --hidden-manifest ~/hidden_eval/manifest.csv
```
- ใช้ split slice `train[1000:10000]` เท่านั้น: เทรนแถว 1,000–8,999 (8,000) · validation 9,000–9,999 (1,000) **ห้ามแตะแถวอื่น**
- ผลที่ต้องได้: `results/train/split.json` · `labels.json` · `prompt.md` · `DATA-CARD.md` (สัญญาอนุญาต) · exit code ≠ 0 ถ้าภาพซ้ำกับชุดลับ (K6) ห้ามเดินต่อ
- ภาพชุดวัดผลลับ **ห้ามส่งออกนอกเครื่องเช่า**

## 4. เทรน LoRA ≤ 60 นาที (phase `train`)

เปิด dashboard + timelapse ก่อนเริ่มเทรน (หัวข้อ 7) แล้ว:
```bash
echo train > ~/hw/PHASE
python3 ai/train/train_lora.py --max-train-minutes 50       # ดู --help: --epochs --lora-rank --lr --batch-size --image-size
```
- ใช้ GPU 1 ใบหรือ 2 ใบ (DDP ผ่าน `torchrun --nproc_per_node 2`) เลือกเองและบันทึกใน `train-config.json`
- เวลาเทรนนับจากบรรทัดแรกถึงสุดท้ายของ `train-log.csv` ต้อง ≤ 60 นาที (K5): สคริปต์กัน (`--max-train-minutes`) และเผื่อเวลา finalize/วัด validation ไว้แล้ว ถ้าช้ากว่าที่คาด ให้ลดตั้งแต่ต้น
- ระหว่างเทรน GPU อย่างน้อย 1 ใบมีมัธยฐาน util ≥ 30% (K4)
- ผลที่ต้องได้: `train-log.csv` · `val-log.csv` · `train-config.json` · `model-card.json` · `curves.png` · adapter + `adapter.tar.gz` ใน `~/hw/results/train/weights/`
- Baseline = โมเดลเดียวกันไม่ใส่ adapter (ไม่ต้องเทรน)
- ข้อมูล validation ใช้เลือก checkpoint เท่านั้น (ห้ามใช้แถวอื่น)

## 5. วัดคุณภาพ ≤ 60 นาที (phase `eval`)

```bash
echo eval > ~/hw/PHASE
export AI_API_KEY=<KEY>
bash ai/serve/cluster.sh keyfile
bash ai/serve/cluster.sh start c3 --model baseline
python3 ai/eval/eval_hidden.py --hidden ~/hidden_eval --labels ~/hw/results/train/labels.json --model baseline --out ~/hw/results/quality/baseline_predictions.jsonl
bash ai/serve/cluster.sh start c3 --model trained --adapter ~/hw/results/train/adapter
python3 ai/eval/eval_hidden.py --hidden ~/hidden_eval --labels ~/hw/results/train/labels.json --model trained  --out ~/hw/results/quality/predictions.jsonl
python3 ai/eval/eval_val.py --url http://127.0.0.1:8080/v1/chat/completions --model baseline
python3 ai/eval/eval_val.py --url http://127.0.0.1:8080/v1/chat/completions --model trained
python3 ai/eval/eval_val.py --report                         # acc_* ลง COMPARE.md
cp ~/hidden_eval/manifest.csv ~/hw/results/quality/manifest.csv
```
- ทุกคำขอผ่าน NGINX `127.0.0.1:8080` · 1 คำขอต่อ 1 รายการ · พร้อมกัน 4 · ไม่ retry · stream + logprobs
- ใช้ system prompt · ขนาดภาพ · `max_tokens=160` ชุดเดียวกันทั้ง baseline และ trained
- ตรวจ: จำนวนบรรทัดของทั้งสองไฟล์ = `manifest.csv` (200) · ไม่มี id ซ้ำ · ทุก `request_id` พบใน `nginx_access.log` (K7) · ทั้ง 2 GPU (`:8001` `:8002`) ได้ ≥ 20% (K8) · `conf`/`logprobs` ไม่เป็นค่าคงที่ (K9)
- `COMPARE.md`: ตัวชี้วัดบน validation ของทั้ง baseline และ trained · ระบุ `id` ที่โมเดลตอบผิดจากชุดลับ 3–10 รายการพร้อมสาเหตุ (M4b ≥ 80% ต้องผิดจริง) · วิเคราะห์ overfitting จาก `train-log.csv`/`val-log.csv`

## 6. ต่อเว็บ (phase `serve`) และฉาก GPU

```bash
echo serve > ~/hw/PHASE
bash ai/serve/cluster.sh start c3 --model trained --adapter ~/hw/results/train/adapter
bash ai/serve/cluster.sh status
```
บนเครื่องเรา แก้ `.env` ของ compose (ไม่ commit): `AI_MODE=gpu` · `AI_BASE_URL=http://<host>:<port8080>` · `AI_API_KEY=<KEY>` · `VAST_INSTANCE_ID=<ID>` แล้ว `docker compose up -d --build` (ต้องตรวจว่า dispatcher ใช้ชื่อโมเดล `shopsnap` กับ adapter: ส่ง `"model": "shopsnap"`)
- ส่ง 10 รายการแรกของ `ORDER` ผ่านเว็บ (ขั้น C1) อัด `evidence/gif/gpu-e2e.gif` · บันทึก `results/deploy/E2E.md` ที่มี `request_id` ที่พบใน `nginx_access.log`
  - สร้าง E2E.md จากข้อมูลจริง (ห้ามพิมพ์มือ): `E2E_PASSWORD=<รหัสผ่านทดสอบ> python3 app/scripts/make_e2e.py --nginx-log results/serving/nginx_access.log --groups 8001,8002 --out results/deploy/E2E.md` — exit 0 เมื่อทุก request_id พบใน log และเจอ upstream ครบทุกกลุ่ม GPU (ทดสอบสคริปต์: `pytest app/scripts/test_make_e2e.py`)

## 7. Dashboard + timelapse (ระหว่าง `train` และ `eval`)

> เครื่องมือที่ใช้ในหัวข้อนี้มีแล้วและผ่านเทสต์ (`dashboard/server.py` · `scripts/vast_capture.py`) ข้อมูลส่วนตัวบนหน้า Vast.ai ถูกเบลอก่อนจับทุกภาพ ซ้อมทุกอย่างได้โดยไม่ต้องมี GPU: `python3 scripts/vast_capture.py --selftest` (ต้องติดตั้ง Playwright + `playwright install chromium` + ffmpeg) และ `python3 dashboard/server.py --root <โฟลเดอร์จำลอง $HOME> --fake-gpu` (ไฟล์ต้องอยู่ใต้ `<root>/hw/...`) · **หน้า Vast.ai จริงยังไม่เคยลอง** ซ้อมกับบัญชีจริงก่อนเช่า (ถ่าย `snapshot` 1 รอบแล้วเปิดภาพดูด้วยตาว่าอีเมล ยอดเงิน และคีย์ถูกเบลอหมด)

```bash
# เครื่องเรา (ก่อนเริ่มเทรน)
python3 scripts/vast_capture.py snapshot --storage-state ~/secure/vast_state.json --out dashboard/runtime/vast.jpg --interval 30 &
python3 dashboard/server.py --remote root@<host> --port <sshport> --vast-image dashboard/runtime/vast.jpg --listen 8765 --tag hw-75b-7fhuqx --nonce 7fhuqxvpywzk &
python3 dashboard/capture.py --phase train --remote root@<host> --port <sshport>     # จับทุก 20 วินาที แล้ว scp ขึ้น ~/evidence/evidence/live/timelapse/frames/
# ช่วง eval: --phase eval
```
- ภาพแต่ละภาพต้องถึงเครื่องเช่า **ภายใน 60 วินาที** หลังเวลาในภาพ (K15) · ห่างกัน 20 ± 5 วินาที
- ก่อนจับทุกภาพต้อง **เบลออีเมล ยอดเงิน และ API key** บนช่อง Vast.ai (สคริปต์ฉีด CSS ให้ ตรวจด้วยตา 3 ภาพแรก)
- จบแต่ละช่วงบนเครื่องเช่า: `ffmpeg -framerate 1 -i frames/train_%04d.jpg -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p train.mp4` (และ `eval`) · ไฟล์ ≤ 10 MB ยาว ≤ 3 นาที

## 8. วัดความจุ 3 แบบ + Failover (phase `load`, `failover`)

```bash
echo load > ~/hw/PHASE
for c in c1 c2 c3; do
  bash ai/serve/cluster.sh start $c --model trained --adapter ~/hw/results/train/adapter
  python3 ai/loadgen/loadgen.py --config $c --hidden ~/hidden_eval --labels ~/hw/results/train/labels.json
done
echo failover > ~/hw/PHASE
bash ai/serve/cluster.sh start c3 --model trained --adapter ~/hw/results/train/adapter
python3 ai/loadgen/failover.py --hidden ~/hidden_eval --labels ~/hw/results/train/labels.json
python3 ai/loadgen/summarize.py
```
- ขั้นผู้ใช้พร้อมกัน N = 1, 2, 4, 8, 16, 32, 64, 128, 256, 512 · warm-up 10 วินาที + วัด 60 วินาที · หยุดเมื่อไม่ผ่าน SLO 2 ขั้นติด
- SLO: p95 `ttft_ms` ≤ 2000 · p5 `speed_tps` ≥ 15.0 · error < 1% (error รวม `completion_tokens` < 2 และสตรีมขาดก่อน `[DONE]`)
- c1 = 1 replica GPU0 `--max-num-seqs 1` · c2 = 1 replica GPU0 `--max-num-seqs` ≥ 2 · c3 = 2 replica หลัง NGINX `least_conn`
- ยิง `127.0.0.1:8080` เท่านั้น · `loadgen_raw.jsonl` ต่อเนื่อง (append) ห้ามลบ · ใช้ **รอบแรก** คิดความจุ
- Failover: วินาที 30 หยุด GPU 1 (`stop-gpu1` = SIGKILL ทั้ง replica `:8002`) วินาที 90 เริ่มใหม่ (`start-gpu1` ใช้เวลาโหลดโมเดลหลายสิบวินาที) · ตรวจ `nginx_error.log` (K11)
- คัดลอก `nginx.conf`/`nginx_c1.conf`/`nginx_c2.conf` ที่ใช้จริงลง `~/hw/results/serving/` · อัด `gpu-load.gif` กับ `gpu-failover.gif` (วินาที 25–45)
- เขียน `SERVING.md`: ความจุ c1/c2/c3 · อัตราส่วน c2÷c1 และ c3÷c2 · ค่าที่ตั้งจริง (`--max-num-seqs` · `--gpu-memory-utilization` · `max_fails` · `fail_timeout`) · คอขวด + ตัวเลข ≥ 2 ค่าจาก `summary.json`

## 9. ปิดงาน (phase `teardown`) — ทำตามลำดับ

| # | ทำอะไร | ที่ไหน |
|---|---|---|
| 1 | ก่อนเข้า `teardown`: weights ทั้งหมด (`adapter.tar.gz`) ต้องอยู่ใน `~/hw/results/train/weights/` แล้ว · `echo teardown > ~/hw/PHASE` · เก็บ `vastai show instance <ID> --raw` (ลบค่าลับ) เป็น `vast_instance_end.json` | เครื่องเช่า |
| 2 | `kill $(cat ~/recorder.pid)` (**ไม่ใช้ -9**) แล้วรอบรรทัด `exit on signal ... final_push=ok` ใน `~/recorder.log` · คัดลอก `~/hw/results/` กลับเครื่องเรา **ห้ามแก้ไฟล์** · ตรวจบน GitHub ว่า commit ล่าสุดของ `evidence-live` มี heartbeat ช่วง `teardown` | ทั้งสอง |
| 3 | `vastai destroy instance <ID> -y` → `vastai show instances` ว่าง → บันทึกพร้อมเวลา UTC บรรทัดแรกเป็น `instances_empty.txt` | เครื่องเรา |
| 4 | **ภายใน 60 นาทีหลังลบ** อัดวิดีโอต่อเนื่อง 1 ไฟล์ (Playwright + storage state, เบลออีเมล/ยอดเงิน/API key): หน้า Billing ที่เห็น instance ป้าย `hw-75b-7fhuqx` → หน้า Instances ว่าง · มุมจอมีนาฬิกา UTC + nonce · ≤ 10 MB ≤ 60 วินาที → `vast_backcheck.mp4` | เครื่องเรา |
| 5 | **หลังลบ 1–24 ชม.**: export CSV จากหน้า Billing → `vast_billing.csv` | เครื่องเรา |
| 6 | push เฉพาะไฟล์ลำดับ 3–5 ขึ้น `evidence-live` (commit ปิดงาน แก้ไฟล์อื่นไม่ได้) | เครื่องเรา |
| 7 | **ลบ fine-grained token `75b`** บน GitHub | เครื่องเรา |
| 8 | เขียน `results/cost.md` จากแถวของ instance ใน `vast_billing.csv` (ยอดรวมต่างไม่เกิน 1% · K12) | เครื่องเรา |
| 9 | คัดลอก `results/` เข้า `hw/results/` ของ repo → commit → `git tag hw-final && git push origin main hw-final` → `gh release create hw-final adapter.tar.gz --title hw-final --notes "weights"` | เครื่องเรา |

เรื่อง `hw_final_commit` ใน `submission.json`: commit ของ tag `hw-final` ย่อมมีไฟล์นี้อยู่ข้างใน จึงใส่ commit ID ของตัวเองลงไฟล์ไม่ได้ (ค่าจะเปลี่ยนทุกครั้งที่แก้) **ยังไม่ทราบว่าผู้สอนต้องการอย่างไร ให้ถามผู้สอนก่อนวันส่ง** ทางเลือก: เว้นว่างไว้ · หรือใส่ commit ก่อนหน้า (parent) ที่ติด tag ไม่ได้ · ส่วน commit ID แบบ 8 ตัวอักษรของ tag `hw-final` กรอกใน Google Form (คุณเป็นคนกรอกเอง)

---

## ที่ต้องทำก่อนเช่า
1. ซ้อม `python3 scripts/vast_capture.py snapshot` กับบัญชี Vast.ai จริง 1 รอบ แล้วดูภาพว่าเบลอครบ (ซ้อม DOM จริงที่ selftest ทดสอบแทนไม่ได้)
2. ซ้อม `python3 dashboard/server.py --root <fake> --fake-gpu` + `dashboard/capture.py --once --no-upload` ให้เห็นภาพ 4 ช่อง
3. ตรวจ `python3 scripts/selfcheck.py --repo . --results hw/results --evidence <clone evidence-live> --release-dir <assets>` หลังกลับจากเครื่องเช่า (ก่อน tag) ต้อง FAIL = 0
4. ซ้อมจริงบน GPU เครื่องเดียวราคาถูก 10–15 นาที (เช่น 1× RTX 4090) เพื่อทดสอบ `train_lora.py` (ไม่กี่ step) · `serve_vllm.sh` + LoRA + logprobs · `cluster.sh` — **การเช่าชุดจริงต้องเป็นเครื่องเดียวต่อเนื่อง 1 ครั้ง** เครื่องซ้อมคือ instance อีกตัวที่ต้องลบทันทีและจะอยู่ในบิล
5. ถามผู้สอนเรื่องค่า `hw_final_commit` ใน `submission.json` (ดูหัวข้อ 9)

---

## 10. ตรวจตัวเองก่อนส่ง (ตามโจทย์ + K-checks ที่เป็นธงแดง)

- [ ] เปิดเว็บใน clone ใหม่ด้วย 3 คำสั่ง · `/api/health` ≤ 600 วินาที (ไม่มี GPU)
- [ ] จำนวนบรรทัด `predictions.jsonl` = `baseline_predictions.jsonl` = `manifest.csv` · ไม่มี id ซ้ำ
- [ ] ทุก `request_id` (predictions · baseline · loadgen_raw) พบใน `nginx_access.log` 1:1 **(K7 ธงแดง)**
- [ ] `$upstream_addr` ทุกบรรทัดเป็น `127.0.0.1` พอร์ต 8001/8002 และกลุ่มละ ≥ 20% **(K8 ธงแดง)**
- [ ] `summary.json` ตรงกับการคำนวณซ้ำจาก `loadgen_raw.jsonl` ไม่เกิน 1% (ความจุและ error ต้องเท่ากันพอดี) (K10)
- [ ] `train-log.csv` ทุกบรรทัดอยู่ในช่วง `train` ≤ 60 นาที · sha256 ของ asset ใน Release อยู่ใน heartbeat ก่อน `teardown` **(K5 ธงแดง)**
- [ ] sha256 ของ `recorder.py` ตรง · hash chain ไม่ขาด · label มี nonce · `tag` ในทุกล็อก **(K1 ธงแดง · K2)**
- [ ] push ของ `evidence-live` ห่างกันไม่เกิน 15 นาทีทุกช่วง (K3)
- [ ] timelapse ทุกภาพมี sha256 ใน heartbeat เรียงต่อเนื่อง 20 ± 5 วินาที (K15)
- [ ] ภาพ/วิดีโอเบลอข้อมูลส่วนตัวแล้ว · JSON ของเครื่องไม่มี `extra_env`/token/key
- [ ] ลบเครื่องแล้ว Instances ว่าง · ลบ token แล้ว · ไม่มี key/token/`.env`/storage state ใน repo **ทุก branch** (หักตรงๆ −10)
- [ ] `git grep -nE 'github_pat_|sk-[A-Za-z0-9]{20}|gho_|ghp_'` ในทุก branch ไม่พบ
- [ ] ส่งก่อนกำหนด: **พุธ 23 ธ.ค. 2569 เวลา 18:00** (README บน GitHub ยังเขียน 20 ธ.ค. · ข้อความจากผู้สอนยืนยัน 23/12 แต่ไม่ระบุเวลา)

## 11. ถ้าพลาด

| อาการ | ทำอย่างไร |
|---|---|
| เครื่องเปิดไม่ขึ้น | ลบทิ้ง · เช่าใหม่ · บันทึกแถวแยกใน `cost.md` · เริ่ม recorder ใหม่บนเครื่องใหม่ |
| `torch.cuda.is_available()` เป็น False | ใช้ image `pytorch/pytorch:*-cuda12.x-cudnn9-runtime` · อย่าเริ่ม train |
| เทรนเกิน 60 นาที | หยุด · ลด epoch/imgsz · ถ้าเกินไปแล้ว K5 จะ FAIL: บันทึกเหตุผลไว้ เตรียมสาธิตสด |
| push `evidence-live` ไม่ผ่าน | recorder เก็บคิวแล้วลองใหม่ · ตรวจ token/สิทธิ์ · ห้าม push เอง |
| GPU 1 ไม่ตอบหลัง failover | `bash ai/serve/cluster.sh start-gpu1` แล้ว `status` |
| ลืมลบเครื่อง | ลบทันที · ค่าเช่าต่อเนื่อง · ตรวจ `vastai show instances` |
