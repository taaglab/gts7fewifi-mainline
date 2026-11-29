# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import json
wanted={0x0:'DEVID',0x4:'REVID',0x2014:'GLOBAL_ENABLES',0x2018:'BLOCK_ENABLES',0x2c04:'REFCLK_INPUT',0x4808:'ASP_CONTROL2',0x4820:'ASP_FRAME_CONTROL5',0x4c00:'DACPCM1_INPUT',0x7000:'AMP_PCM_CONTROL',0x11004:'DSP_MBOX_2',0x11024:'DSP_VIRT1_MBOX_2'}
for dev in ['1-0030','1-0031']:
 vals={}
 with open('/sys/kernel/debug/regmap/'+dev+'/registers') as f:
  for line in f:
   k,_,v=line.partition(':')
   try:addr=int(k,16)
   except ValueError:continue
   if addr>max(wanted):break
   if addr in wanted:
    try:vals[wanted[addr]]=int(v.strip(),16)
    except ValueError: vals[wanted[addr]]=v.strip()
 print(dev, json.dumps({k:hex(v) if isinstance(v,int) else v for k,v in vals.items()}))
 assert vals.get('GLOBAL_ENABLES')==0,(dev,'global enable is not off')
 assert isinstance(vals.get('BLOCK_ENABLES'),int) and not(vals['BLOCK_ENABLES']&1),(dev,'amp enable is not off')
