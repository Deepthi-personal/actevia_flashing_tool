from collections import OrderedDict
ecu_ip_addr = "127.0.0.1"
MAX_RETRIES = 3
RETRY_DELAY = 2
logdir_path = ""
outdir_path = ""
flash_modes = {}
current_session_id = None
db_name = "flashtooldb.db"
flash_history_table = "FlashHistory"
parent_table = {
    flash_history_table: {
        "columns": OrderedDict({
            "flash_id": "TEXT",
            "session_id": "TEXT",
            "start_ts": "TEXT",
            "end_ts": "TEXT",
            "dur_minutes": "REAL",
            "ecu_name": "TEXT",
            "mode": "TEXT",
            "status": "TEXT",
            "failure_reason": "TEXT",
        }),
        "primary_key": ["flash_id"]
    }
}

CMDS = {
    "step3_bootscr_verify": "ls {step3_boot_scr_dst_ls} | grep {filename} && echo 'file present' || echo 'file not present'",
    "step4_remove_qnx": "rm  {step4_remove_qnx}",
    "step4_remove_qnx_ls": "ls {step4_remove_qnx_ls} | grep {filename} && echo 'Still exists!' || echo 'Removed successfully'",
    "step6_sync": "sync",  # && sudo shutdown now
    "step10_verify_nor": "ls {step10_ls_nor}/{nor_file} && echo 'Copy successful' || echo 'Copy failed'",
    "step11_flash_nor": "truncate -s 0 /home/debian/flash/fake_nor_flash.bin && dd if=/home/debian/flash/nor_image_sbl.img of=/home/debian/flash/fake_nor_flash.bin",
    "step12_ps": "ps -ef",
    "step12_kill": "kill -9 {pid}",
    "step12_pidin_ar_dsk": "cd /home/debian/flash && touch emmc1 emmc2",
    "step12_flash_boot_emmc1": "dd if=/tmp/demo_boot_partition.img of=/home/debian/flash/emmc1 bs=1M",
    "step12_flash_boot_emmc2": "dd if=/tmp/demo_boot_partition.img of=/home/debian/flash/emmc2 bs=1M",
    "step12_boot_verify": "ls {step12_boot_copy} | grep {filename} && echo 'file present' || echo 'file not present'",
    "step13_emmc_verify": "ls {step13_flash_emmc} | grep {filename} && echo 'file present' || echo 'file not present'"

}

timezones=[
                "UTC-12 (Baker Island)",
                "UTC-11 (American Samoa)",
                "UTC-10 (Hawaii)",
                "UTC-9 (Alaska)",
                "UTC-8 (Pacific Time)",
                "UTC-7 (Mountain Time)",
                "UTC-6 (Central Time)",
                "UTC-5 (Eastern Time)",
                "UTC-4 (Atlantic Time)",
                "UTC-3 (Brazil/Argentina)",
                "UTC-2 (Mid-Atlantic)",
                "UTC-1 (Azores)",
                "UTC+0 (London/GMT)",
                "UTC+1 (Berlin/Paris/Rome)",
                "UTC+2 (Cairo/Johannesburg)",
                "UTC+3 (Moscow/Istanbul/Dubai)",
                "UTC+4 (Abu Dhabi/Baku)",
                "UTC+4:30 (Afghanistan)",
                "UTC+5 (Pakistan/Maldives)",
                "UTC+5:30 (India/Sri Lanka)",
                "UTC+6 (Bangladesh)",
                "UTC+7 (Bangkok/Hanoi)",
                "UTC+8 (China/Singapore/Perth)",
                "UTC+9 (Tokyo/Seoul)",
                "UTC+9:30 (Adelaide)",
                "UTC+10 (Sydney/Guam)",
                "UTC+11 (Solomon Islands)",
                "UTC+12 (New Zealand/Fiji)"
            ]