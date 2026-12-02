$F = 'C:\development\fooocus\Fooocus_win64_2-5-0'
$G = "$env:USERPROFILE\.claude\skills\fooocus\fooocus_gen.py"
$S = 'work'

$base = 'full body character of a young man, space janitor, light grey jumpsuit with magenta sleeves, short brown hair, black boots, hand-painted 2D point-and-click adventure game character art, clean shapes, crisp outlines, soft cel shading, isolated on a plain flat green background'
$neg = 'pixelated, pixel art, blocky, jpeg artifacts, blurry, extra limbs, extra fingers, deformed, text, watermark, frame, shadow on background, scenery, gradient background, photo, 3d render'

$jobs = @(
  @{ f = 'loop_00_cel_00'; p = "$base, side view facing right, standing mid-step" },
  @{ f = 'loop_00_cel_02'; p = "$base, side view facing right, walking" },
  @{ f = 'loop_02_cel_00'; p = "$base, front view facing the viewer, standing" },
  @{ f = 'loop_03_cel_00'; p = "$base, back view facing away from the viewer, standing" }
)

foreach ($d in @('0.5', '0.65')) {
  foreach ($j in $jobs) {
    $out = "$S\sd_out\d$d\$($j.f)"
    New-Item -ItemType Directory -Force $out | Out-Null
    & "$F\python_embeded\python.exe" -s $G img2img --image "$S\sd_in\$($j.f).png" --prompt $j.p --neg $neg --out $out --w 832 --h 1216 --denoise $d --seed 4242 --steps 30 --cfg 5.0
  }
}
"DONE"
