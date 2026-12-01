import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave
from PIL import Image
from openmotion.cli import load, subtitles, timestamp, render

class StoryboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'story.json'
        self.data={'version':1,'width':320,'height':240,'fps':24,'scenes':[{'duration':0.51,'title':'Hello','caption':'First'},{'duration':0.5,'body':'World','caption':'Second'}]}
    def write(self):
        self.path.write_text(json.dumps(self.data)); return load(self.path)
    def test_frame_rounding(self):
        self.assertEqual([s['frames'] for s in self.write()['scenes']],[12,12])
    def test_srt(self):
        self.assertIn('00:00:00,500 --> 00:00:01,000',subtitles(self.write()))
    def test_timestamp(self):
        self.assertEqual(timestamp(24*3661,24),'01:01:01,000')
    def test_invalid_dimensions(self):
        self.data['width']=321
        with self.assertRaises(ValueError): self.write()
    def test_invalid_duration(self):
        self.data['scenes'][0]['duration']=-1
        with self.assertRaises(ValueError): self.write()
    def test_invalid_color(self):
        self.data['scenes'][0]['background']='red'
        with self.assertRaises(ValueError): self.write()
    def test_unknown_field(self):
        self.data['scenes'][0]['typo']=True
        with self.assertRaises(ValueError): self.write()
    def test_path_traversal(self):
        self.data['scenes'][0]['image']='../secret.png'
        with self.assertRaisesRegex(ValueError,'outside'): self.write()
    def test_missing_asset(self):
        self.data['audio']='missing.wav'
        with self.assertRaisesRegex(ValueError,'missing'): self.write()
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_render(self):
        out=self.path.parent/'output.mp4'; render(self.write(),out)
        probe=subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,nb_frames','-of','json',str(out)])
        streams=json.loads(probe)['streams']; self.assertEqual(streams[0]['codec_name'],'h264'); self.assertEqual(int(streams[0]['nb_frames']),24)
        self.assertTrue(out.with_suffix('.srt').is_file())
        with self.assertRaisesRegex(ValueError,'exists'): render(self.write(),out)


    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_audio_and_image(self):
        image=self.path.parent/'image.png'; Image.new('RGB',(100,100),'green').save(image)
        audio=self.path.parent/'short.wav'
        with wave.open(str(audio),'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\0\0'*2000)
        self.data['audio']='short.wav'; self.data['scenes'][0]['image']='image.png'
        out=self.path.parent/'with_audio.mp4'; render(self.write(),out)
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,duration','-of','json',str(out)]))
        self.assertEqual([s['codec_name'] for s in probe['streams']],['h264','aac'])
        self.assertAlmostEqual(float(probe['streams'][1]['duration']),1.0,places=2)

if __name__=='__main__': unittest.main()
