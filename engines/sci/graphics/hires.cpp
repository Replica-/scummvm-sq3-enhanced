/* ScummVM - Graphic Adventure Engine
 *
 * ScummVM is the legal property of its developers, whose names
 * are too numerous to list here. Please refer to the COPYRIGHT
 * file distributed with this source distribution.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 */

#define FORBIDDEN_SYMBOL_EXCEPTION_getenv

#include "common/scummsys.h"
#include "common/algorithm.h"
#include "common/debug.h"
#include "common/events.h"
#include "common/file.h"
#include "common/fs.h"
#include "common/system.h"
#include "engines/engine.h"
#include "engines/util.h"
#include "graphics/blit.h"
#include "graphics/cursorman.h"
#include "graphics/palette.h"
#include "graphics/pixelformat.h"
#include "graphics/surface.h"
#include "image/png.h"

#include "sci/sci.h"
#include "sci/graphics/helpers.h"
#include "sci/graphics/drivers/gfxdriver_intern.h"
#include "sci/graphics/hires.h"
#include "sci/graphics/palette16.h"
#include "sci/graphics/ports.h"
#include "sci/graphics/screen.h"
#include "sci/graphics/verbbar.h"

#include <stdlib.h>

namespace Sci {

HiResSprites *g_hiresSprites = nullptr;

static Common::String normalisePath(const char *dir) {
	Common::String out(dir);
	for (uint i = 0; i < out.size(); i++) {
		if (out[i] == '\\')
			out.setChar('/', i);
	}
	while (out.size() > 1 && out.lastChar() == '/')
		out.deleteLastChar();
	return out;
}

static const char *envOrNull(const char *name) {
	const char *v = getenv(name);
	return (v && *v) ? v : nullptr;
}

// ---------------------------------------------------------------------------
// HiResSprites: tracks which screen pixels belong to replaced cels
// ---------------------------------------------------------------------------

HiResSprites *HiResSprites::createFromEnvironment() {
	const char *dir = envOrNull("SCI_HIRES_DIR");
	return dir ? new HiResSprites(normalisePath(dir)) : nullptr;
}

HiResSprites::HiResSprites(const Common::String &dir) : _dir(dir), _screen(nullptr), _width(0), _height(0),
	_picArt(nullptr), _logDraws(envOrNull("SCI_HIRES_LOG") != nullptr) {
	if (const char *d = envOrNull("SCI_HIRES_DUMP_PICS"))
		_dumpPicsDir = normalisePath(d);
	loadViewTints();
}

void HiResSprites::loadViewTints() {
	Common::FSNode node{Common::Path(_dir + "/views.txt")};
	Common::File f;
	if (!node.exists() || !f.open(node))
		return;
	while (!f.eos()) {
		const Common::String line = f.readLine();
		int variant, base, loop, cel;
		Tint t;
		if (sscanf(line.c_str(), "skip %d %d %d", &variant, &loop, &cel) == 3) {
			_variantSkip[((uint32)variant << 16) | ((loop & 0xFF) << 8) | (cel & 0xFF)] = true;
			continue;
		}
		if (sscanf(line.c_str(), "tint %d %d %f %f %f %f %f %f %f %f %f %f %f %f", &variant, &base, &t.m[0], &t.m[1],
		           &t.m[2], &t.m[3], &t.m[4], &t.m[5], &t.m[6], &t.m[7], &t.m[8], &t.m[9], &t.m[10], &t.m[11]) != 14)
			continue;
		_variantBase[variant] = base;
		_variantTint[variant] = t;
		if (!_tintState.contains(base)) {
			TintState st;
			st.now = st.target = Tint::identity();
			_tintState[base] = st;
		}
		debug(1, "HiRes: view %d is view %d in other light", variant, base);
	}
}

const HiResSprites::Tint *HiResSprites::tintFor(const Record &rec) {
	if (rec.tintKey == 0xFFFF || !_tintState.contains(rec.tintKey))
		return nullptr;
	TintState &st = _tintState[rec.tintKey];
	// fade towards the light the game shows now: about a quarter of a second
	const uint32 now = g_system->getMillis();
	const float k = MIN<float>(1.0f, (now - st.last) / 250.0f);
	st.last = now;
	for (int i = 0; i < 12; i++)
		st.now.m[i] += (st.target.m[i] - st.now.m[i]) * k;
	return st.now.isIdentity() ? nullptr : &st.now;
}

bool HiResSprites::tintFading(Common::Rect &rect) {
	for (Common::HashMap<uint16, TintState>::iterator it = _tintState.begin(); it != _tintState.end(); ++it) {
		const TintState &st = it->_value;
		for (int i = 0; i < 12; i++) {
			if (ABS(st.now.m[i] - st.target.m[i]) > 0.004f && !st.rect.isEmpty()) {
				rect = st.rect;
				return true;
			}
		}
	}
	return false;
}

HiResSprites::~HiResSprites() {
	for (uint i = 0; i < _owned.size(); i++)
		delete _owned[i];
}

HiResSprites::Replacement *HiResSprites::loadPng(const Common::String &path) {
	Common::FSNode node{Common::Path(path)};
	Common::File file;
	if (!node.exists() || !file.open(node))
		return nullptr;
	Image::PNGDecoder decoder;
	if (!decoder.loadStream(file) || !decoder.getSurface())
		return nullptr;
	const Graphics::PixelFormat rgba = Graphics::PixelFormat::createFormatRGBA32();
	const Graphics::Palette &pal = decoder.getPalette();
	Graphics::Surface *conv = decoder.getSurface()->convertTo(rgba, pal.data(), pal.size());
	if (!conv)
		return nullptr;
	Replacement *art = new Replacement();
	art->width = conv->w;
	art->height = conv->h;
	art->rgba.resize(conv->w * conv->h * 4);
	for (int y = 0; y < conv->h; y++) {
		const uint32 *row = (const uint32 *)conv->getBasePtr(0, y);
		for (int x = 0; x < conv->w; x++) {
			byte a, r, g, b;
			rgba.colorToARGB(row[x], a, r, g, b);
			byte *d = &art->rgba[(y * conv->w + x) * 4];
			d[0] = r; d[1] = g; d[2] = b; d[3] = a;
		}
	}
	conv->free();
	delete conv;
	_owned.push_back(art);
	debug(1, "HiRes: loaded %s (%dx%d)", path.c_str(), art->width, art->height);
	return art;
}

void HiResSprites::pictureDrawn(uint16 picId, bool addToFlag, const Common::Rect &picRect) {
	if (_logDraws)
		debug(1, "HiRes: picture %d%s", picId, addToFlag ? " (added)" : "");
	if (addToFlag || !_screen)
		return; // an overlay: pixels it changed no longer match the snapshot and stay as drawn

	if (!_picCache.contains(picId)) {
		Replacement *art = loadPng(Common::String::format("%s/pic_%03d.png", _dir.c_str(), picId));
		if (art && (art->width != _width * kScale || art->height != _height * kScale)) {
			warning("HiRes: pic_%03d.png must be %dx%d, ignored", picId, _width * kScale, _height * kScale);
			art = nullptr;
		}
		_picCache[picId] = art;
	}
	_picArt = _picCache[picId];
	_picRect = picRect;
	_picRect.clip(Common::Rect(0, 0, _width, _height));
	for (int16 y = 0; y < _height; y++)
		for (int16 x = 0; x < _width; x++)
			_picVisual[y * _width + x] = _screen->getVisual(x, y);

	if (!_dumpPicsDir.empty() && g_sci->_gfxPalette16) {
		byte pal[256 * 3];
		const Palette &sys = g_sci->_gfxPalette16->_sysPalette;
		for (int i = 0; i < 256; i++) {
			pal[i * 3] = sys.colors[i].r;
			pal[i * 3 + 1] = sys.colors[i].g;
			pal[i * 3 + 2] = sys.colors[i].b;
		}
		Graphics::Surface s;
		s.init(_width, _height, _width, _picVisual.data(), Graphics::PixelFormat::createFormatCLUT8());
		Common::DumpFile f;
		if (f.open(Common::Path(Common::String::format("%s/pic_%03d.png", _dumpPicsDir.c_str(), picId)), true)) {
			Image::writePNG(f, s, pal, 256);
			f.finalize();
		}
		// the priority screen, as grey levels (0-15 x 17), to check depth after a redraw
		Common::Array<byte> prio(_width * _height);
		for (int16 y = 0; y < _height; y++)
			for (int16 x = 0; x < _width; x++)
				prio[y * _width + x] = _screen->getPriority(x, y);
		byte grey[256 * 3];
		for (int i = 0; i < 256; i++)
			grey[i * 3] = grey[i * 3 + 1] = grey[i * 3 + 2] = MIN(255, i * 17);
		s.init(_width, _height, _width, prio.data(), Graphics::PixelFormat::createFormatCLUT8());
		Common::DumpFile f2;
		if (f2.open(Common::Path(Common::String::format("%s/pic_%03d_priority.png", _dumpPicsDir.c_str(), picId)), true)) {
			Image::writePNG(f2, s, grey, 256);
			f2.finalize();
		}
	}
}

void HiResSprites::attach(GfxScreen *screen, uint16 width, uint16 height) {
	_screen = screen;
	_width = width;
	_height = height;
	_owner.resize(width * height);
	_under.resize(width * height);
	_ownColor.resize(width * height);
	_picVisual.resize(width * height);
	clearAll();
}

void HiResSprites::clearAll() {
	for (uint i = 0; i < _owner.size(); i++)
		_owner[i] = 0;
}

const HiResSprites::Replacement *HiResSprites::findReplacement(uint16 viewId, int16 loopNo, int16 celNo) {
	const uint32 key = ((uint32)viewId << 16) | ((loopNo & 0xFF) << 8) | (celNo & 0xFF);
	Common::HashMap<uint32, Replacement *>::const_iterator it = _cache.find(key);
	if (it != _cache.end())
		return it->_value;

	Replacement *art = loadPng(Common::String::format("%s/view_%03d/loop_%02d_cel_%02d.png", _dir.c_str(), viewId, loopNo, celNo));
	_cache[key] = art;
	return art;
}

uint16 HiResSprites::beginCel(uint16 viewId, int16 loopNo, int16 celNo, const Common::Rect &screenRect, byte priority) {
	if (!_screen)
		return 0;
	if (_logDraws) {
		const uint32 key = ((uint32)viewId << 16) | ((loopNo & 0xFF) << 8) | (celNo & 0xFF);
		if (!_loggedCels.contains(key)) {
			_loggedCels[key] = true;
			debug(1, "HiRes: cel view %d loop %d cel %d at %d,%d %dx%d priority %d", viewId, loopNo, celNo,
				screenRect.left, screenRect.top, screenRect.width(), screenRect.height(), priority);
		}
	}
	// A lighting variant (Roger in shadow ...) is drawn as its base view's art, recoloured,
	// when the base has the same frame at the same size.
	uint16 artView = viewId;
	uint16 tintKey = 0xFFFF;
	Tint target = Tint::identity();
	// (Which frames match is worked out offline - views.txt's skip lines - because asking the
	// view cache here, while a view is being drawn, can throw that view out from under it.)
	if (_variantBase.contains(viewId)) {
		if (!_variantSkip.contains(((uint32)viewId << 16) | ((loopNo & 0xFF) << 8) | (celNo & 0xFF))) {
			const uint16 base = _variantBase[viewId];
			artView = base;
			tintKey = base;
			target = _variantTint[viewId];
		}
	} else if (_tintState.contains(viewId)) {
		tintKey = viewId; // the base itself: back to its own colours
	}
	const Replacement *art = findReplacement(artView, loopNo, celNo);
	if (!art)
		return 0;
	if (tintKey != 0xFFFF) {
		TintState &st = _tintState[tintKey];
		if (st.last == 0)
			st.now = target; // first sight: no fade in from nowhere
		st.target = target;
		st.rect = screenRect;
		if (st.last == 0)
			st.last = g_system->getMillis();
	}
	if (_records.size() >= 0xFFFF) {
		clearAll();
		_records.clear();
	}
	Record rec;
	rec.rect = screenRect;
	rec.priority = priority;
	rec.art = art;
	rec.tintKey = tintKey;
	_records.push_back(rec);
	return _records.size();
}

void HiResSprites::claim(int16 x, int16 y, uint16 recordId, byte newColor) {
	if (x < 0 || y < 0 || x >= _width || y >= _height)
		return;
	const uint idx = y * _width + x;
	const byte current = _screen->getVisual(x, y);
	// Keep the colour of what is really behind: if a replaced sprite already
	// owns this pixel, what it had underneath is still the background.
	if (!(_owner[idx] != 0 && _ownColor[idx] == current))
		_under[idx] = current;
	_owner[idx] = recordId;
	_ownColor[idx] = newColor;
}

void HiResSprites::bitsSave(const Common::Rect &rect, byte *&memoryPtr) const {
	for (int16 y = rect.top; y < rect.bottom; y++) {
		for (int16 x = rect.left; x < rect.right; x++) {
			const uint idx = y * _width + x;
			*memoryPtr++ = _owner[idx] & 0xFF;
			*memoryPtr++ = _owner[idx] >> 8;
			*memoryPtr++ = _under[idx];
			*memoryPtr++ = _ownColor[idx];
		}
	}
}

void HiResSprites::bitsRestore(const Common::Rect &rect, const byte *&memoryPtr) {
	for (int16 y = rect.top; y < rect.bottom; y++) {
		for (int16 x = rect.left; x < rect.right; x++) {
			const uint idx = y * _width + x;
			uint16 id = memoryPtr[0] | (memoryPtr[1] << 8);
			if (id > _records.size())
				id = 0; // saved before the record list was reset
			_owner[idx] = id;
			_under[idx] = memoryPtr[2];
			_ownColor[idx] = memoryPtr[3];
			memoryPtr += 4;
		}
	}
}

// ---------------------------------------------------------------------------
// HiResSpriteDriver: 4x, full colour
// ---------------------------------------------------------------------------

class HiResSpriteDriver : public GfxDriver {
public:
	HiResSpriteDriver(HiResSprites *sprites, uint16 lowW, uint16 lowH);
	~HiResSpriteDriver() override;

	bool initScreen(const Graphics::PixelFormat *srcRGBFormat) override;
	void setPalette(const byte *colors, uint start, uint num, bool update, const PaletteMod *palMods, const byte *palModMapping) override;
	void copyRectToScreen(const byte *src, int srcX, int srcY, int pitch, int destX, int destY, int w, int h, const PaletteMod *palMods, const byte *palModMapping) override;
	void replaceCursor(const void *cursor, uint w, uint h, int hotspotX, int hotspotY, uint32 keycolor) override;
	void replaceMacCursor(const Graphics::Cursor *cursor) override;
	Common::Point getMousePos() const override;
	void setMousePos(const Common::Point &pos) const override;
	void setShakePos(int shakeXOffset, int shakeYOffset) const override;
	void clearRect(const Common::Rect &r) const override;
	void copyCurrentBitmap(byte *dest, uint32 size) const override;
	void copyCurrentPalette(byte *dest, int start, int num) const override;
	void drawTextFontGlyph(const byte *, int, int, int, int, int, int, const PaletteMod *, const byte *) override {}
	bool supportsPalIntensity() const override { return true; }
	bool supportsHiResGraphics() const override { return false; }
	bool driverBasedTextRendering() const override { return false; }

private:
	enum { S = HiResSprites::kScale };

	void refresh(Common::Rect r);
	void compose(const Common::Rect &r);
	void drawRecord(const HiResSprites::Record &rec, const Common::Rect &clipHi);
	void scriptedRun();
	void runScript();
	void writeShot();
	void updateVerbBar(const Common::Point &hi);
	void applyCursor();
	bool inWindow(int x, int y) const {
		for (uint i = 0; i < _windows.size(); i++)
			if (_windows[i].contains(x, y))
				return true;
		return false;
	}
	Common::Array<Common::Rect> _windows; // open game windows, gathered at each compose
	uint _loggedWindows = 0;
	bool _inScriptedRun = false;

	// the game's own cursor (4x), kept so it can come back after a verb cursor
	uint _gameCurW = 0, _gameCurH = 0;
	int _gameCurHotX = 0, _gameCurHotY = 0;
	uint32 _gameCurKey = 0;
	const VerbBar::Cursor *_verbCursor = nullptr; // shown instead of the game's, when set
	Common::Array<byte> _verbCursorPixels;

	HiResSprites *_sprites;
	const uint16 _lowW, _lowH;
	Graphics::PixelFormat _format;       // composition format (RGBA32)
	Graphics::PixelFormat _screenFormat; // what the backend gave us
	byte *_bmp;         // what the game last showed, 8-bit, lowW x lowH
	uint32 *_hires;     // the composed 4x frame
	byte *_push;        // conversion buffer when the screen format differs
	byte _pal[256 * 3];
	uint32 _pal32[256];
	Common::Array<byte> _cursor;

	// Headless test support (environment variables, all optional):
	//  SCI_HIRES_SHOTS=<folder>  save shot_NNNN.png (4x) and low_NNNN.png every SCI_HIRES_SHOT_MS (1000)
	//  SCI_HIRES_KEYS="ms:key;ms:key"  press keys at those times (esc, enter, space, up, down, left, right,
	//                                  text=<words> types the words, any other single character)
	//  SCI_HIRES_QUIT_MS=<ms>    quit after that long
	Common::String _shotDir;
	uint32 _shotInterval, _startTime, _lastShot, _quitAt;
	int _shotCount;
	struct ScriptedKey { uint32 at; Common::String what; };
	Common::Array<ScriptedKey> _keys;
	uint _nextKey;
	bool _quitSent;
};

HiResSpriteDriver::HiResSpriteDriver(HiResSprites *sprites, uint16 lowW, uint16 lowH) :
	GfxDriver(lowW * S, lowH * S, 256), _sprites(sprites), _lowW(lowW), _lowH(lowH), _bmp(nullptr), _hires(nullptr), _push(nullptr),
	_shotInterval(1000), _startTime(0), _lastShot(0), _quitAt(0), _shotCount(0), _nextKey(0), _quitSent(false) {
	memset(_pal, 0, sizeof(_pal));
	memset(_pal32, 0, sizeof(_pal32));
}

HiResSpriteDriver::~HiResSpriteDriver() {
	delete[] _bmp;
	delete[] _hires;
	delete[] _push;
}

bool HiResSpriteDriver::initScreen(const Graphics::PixelFormat *srcRGBFormat) {
	if (srcRGBFormat && !srcRGBFormat->isCLUT8())
		return false; // hi-colour videos are not handled by this driver

	if (!_ready) {
		// Compose in 32-bit; send to the screen in the best format it offers
		// (32-bit, else 16-bit), converting on the way when they differ.
		_format = Graphics::PixelFormat::createFormatRGBA32();
		Graphics::PixelFormat chosen;
		bool found = false;
		Common::List<Graphics::PixelFormat> formats = g_system->getSupportedFormats();
		for (int want = 4; want >= 2 && !found; want -= 2) {
			for (Common::List<Graphics::PixelFormat>::const_iterator i = formats.begin(); i != formats.end(); ++i) {
				if (i->bytesPerPixel == want) {
					chosen = *i;
					found = true;
					break;
				}
			}
		}
		if (!found)
			error("HiRes sprites: the graphics backend offers no RGB screen format");

		initGraphics(_screenW, _screenH, &chosen);
		_screenFormat = g_system->getScreenFormat();
		if (_screenFormat.bytesPerPixel < 2)
			error("HiRes sprites: could not get an RGB screen");
		debug(1, "HiRes: %dx%d screen, %d bytes per pixel", _screenW, _screenH, _screenFormat.bytesPerPixel);

		_bmp = new byte[_lowW * _lowH]();
		_hires = new uint32[_screenW * _screenH]();
		if (_screenFormat != _format)
			_push = new byte[_screenW * _screenH * _screenFormat.bytesPerPixel]();
		_pixelSize = _screenFormat.bytesPerPixel;

		if (const char *dir = envOrNull("SCI_HIRES_SHOTS"))
			_shotDir = normalisePath(dir);
		if (const char *ms = envOrNull("SCI_HIRES_SHOT_MS"))
			_shotInterval = MAX<uint32>(50, atoi(ms));
		if (const char *ms = envOrNull("SCI_HIRES_QUIT_MS"))
			_quitAt = atoi(ms);
		if (const char *keys = envOrNull("SCI_HIRES_KEYS")) {
			Common::String all(keys);
			uint pos = 0;
			while (pos < all.size()) {
				uint end = pos;
				while (end < all.size() && all[end] != ';')
					end++;
				Common::String item(all.c_str() + pos, end - pos);
				const char *colon = strchr(item.c_str(), ':');
				if (colon) {
					ScriptedKey k;
					k.at = atoi(item.c_str());
					k.what = Common::String(colon + 1);
					_keys.push_back(k);
				}
				pos = end + 1;
			}
		}
		_startTime = g_system->getMillis();
		_ready = true;
		if (!g_verbBar)
			g_verbBar = VerbBar::create(_sprites->dir()); // only when the art is there (<dir>/ui)
	}
	return true;
}

void HiResSpriteDriver::setPalette(const byte *colors, uint start, uint num, bool update, const PaletteMod *, const byte *) {
	GFXDRV_ASSERT_READY;
	memcpy(_pal + start * 3, colors, num * 3);
	for (uint i = start; i < start + num; i++)
		_pal32[i] = _format.RGBToColor(_pal[i * 3], _pal[i * 3 + 1], _pal[i * 3 + 2]);
	if (update)
		refresh(Common::Rect(0, 0, _lowW, _lowH));
	CursorMan.replaceCursorPalette(_pal, 0, 256);
}

void HiResSpriteDriver::copyRectToScreen(const byte *src, int srcX, int srcY, int pitch, int destX, int destY, int w, int h, const PaletteMod *, const byte *) {
	GFXDRV_ASSERT_READY;
	src += srcY * pitch + srcX;
	for (int y = 0; y < h; y++) {
		if (destY + y < 0 || destY + y >= _lowH)
			continue;
		memcpy(_bmp + (destY + y) * _lowW + destX, src + y * pitch, w);
	}
	refresh(Common::Rect(destX, destY, destX + w, destY + h));
}

void HiResSpriteDriver::refresh(Common::Rect r) {
	r.grow(HiResSprites::kMaxSpill);
	r.clip(Common::Rect(0, 0, _lowW, _lowH));
	if (r.isEmpty())
		return;
	compose(r);
	if (g_verbBar)
		g_verbBar->draw(_hires, _screenW, _format, Common::Rect(r.left * S, r.top * S, r.right * S, r.bottom * S));
	const uint32 *src = _hires + r.top * S * _screenW + r.left * S;
	if (_push) {
		const int bpp = _screenFormat.bytesPerPixel;
		Graphics::crossBlit(_push, (const byte *)src, r.width() * S * bpp, _screenW * 4, r.width() * S, r.height() * S, _screenFormat, _format);
		g_system->copyRectToScreen(_push, r.width() * S * bpp, r.left * S, r.top * S, r.width() * S, r.height() * S);
	} else {
		g_system->copyRectToScreen(src, _screenW * 4, r.left * S, r.top * S, r.width() * S, r.height() * S);
	}
	scriptedRun();
}

void HiResSpriteDriver::compose(const Common::Rect &r) {
	// Open windows (message boxes, dialogs, the input line) show exactly what the game drew:
	// a box pixel that happens to match the room's colour there must not turn into room art.
	_windows.clear();
	if (g_sci && g_sci->_gfxPorts)
		g_sci->_gfxPorts->openWindowRects(_windows);
	if (_windows.size() != _loggedWindows) {
		_loggedWindows = _windows.size();
		for (uint i = 0; i < _windows.size(); i++)
			debug(1, "HiRes: open window %d: %d,%d - %d,%d", i, _windows[i].left, _windows[i].top, _windows[i].right, _windows[i].bottom);
	}

	const bool silent = g_verbBar && g_verbBar->silent();

	// 1. the screen, with replaced sprites taken out (what was under them shows)
	for (int16 y = r.top; y < r.bottom; y++) {
		for (int16 x = r.left; x < r.right; x++) {
			byte c = _bmp[y * _lowW + x];
			if (inWindow(x, y)) {
				// the game's input line taking a sentence from the verb bar: leave what was
				// on screen there, so the line never shows (only the game's answer does)
				if (silent)
					continue;
				const uint32 col = _pal32[c];
				uint32 *d = _hires + (y * S) * _screenW + x * S;
				for (int j = 0; j < S; j++, d += _screenW)
					for (int i = 0; i < S; i++)
						d[i] = col;
				continue;
			}
			if (_sprites->isOwned(x, y, c))
				c = _sprites->underAt(x, y);
			uint32 *d = _hires + (y * S) * _screenW + x * S;
			// the room background where it still shows, from its 4x painting
			if (const byte *bg = _sprites->pictureBlock(x, y, c)) {
				const int bgPitch = _sprites->pictureArtWidth() * 4;
				for (int j = 0; j < S; j++, d += _screenW, bg += bgPitch)
					for (int i = 0; i < S; i++)
						d[i] = _format.RGBToColor(bg[i * 4], bg[i * 4 + 1], bg[i * 4 + 2]);
				continue;
			}
			const uint32 col = _pal32[c];
			for (int j = 0; j < S; j++, d += _screenW)
				for (int i = 0; i < S; i++)
					d[i] = col;
		}
	}

	if (_sprites->logDraws()) {
		// diagnostics: sprite pixels the screen no longer matches (they show as the low-res game)
		int stale = 0;
		uint16 who = 0;
		for (int16 y = r.top; y < r.bottom; y++)
			for (int16 x = r.left; x < r.right; x++)
				if (_sprites->ownerAt(x, y) && !_sprites->isOwned(x, y, _bmp[y * _lowW + x]) && !inWindow(x, y)) {
					stale++;
					who = _sprites->ownerAt(x, y);
				}
		if (stale >= 60) {
			const HiResSprites::Record &rec = _sprites->record(who);
			debug(1, "HiRes: %d stale sprite pixels in %d,%d-%d,%d (record %d at %d,%d)", stale, r.left, r.top, r.right, r.bottom,
			      who, rec.rect.left, rec.rect.top);
		}
	}

	// 2. every replaced sprite still on screen near this rect, in draw order
	Common::Rect scan(r);
	scan.grow(HiResSprites::kMaxSpill);
	scan.clip(Common::Rect(0, 0, _lowW, _lowH));
	Common::Array<uint16> ids;
	for (int16 y = scan.top; y < scan.bottom; y++) {
		for (int16 x = scan.left; x < scan.right; x++) {
			const uint16 id = _sprites->ownerAt(x, y);
			if (id && _sprites->isOwned(x, y, _bmp[y * _lowW + x]) && Common::find(ids.begin(), ids.end(), id) == ids.end())
				ids.push_back(id);
		}
	}
	Common::sort(ids.begin(), ids.end());

	const Common::Rect clipHi(r.left * S, r.top * S, r.right * S, r.bottom * S);
	for (uint i = 0; i < ids.size(); i++)
		drawRecord(_sprites->record(ids[i]), clipHi);
}

void HiResSpriteDriver::drawRecord(const HiResSprites::Record &rec, const Common::Rect &clipHi) {
	const HiResSprites::Replacement *art = rec.art;
	GfxScreen *screen = _sprites->screen();
	const int celW = rec.rect.width() * S;
	const int celH = rec.rect.height() * S;
	const int x0 = rec.rect.left * S + (celW - art->width) / 2;
	const int y0 = rec.rect.top * S + (celH - art->height) / 2;

	Common::Rect dst(x0, y0, x0 + art->width, y0 + art->height);
	dst.clip(clipHi);
	if (dst.isEmpty())
		return;
	// a character in other light: its own art recoloured (true colour), fading between lights
	const HiResSprites::Tint *tint = _sprites->tintFor(rec);
	float tm[12];
	if (tint)
		for (int i = 0; i < 12; i++)
			tm[i] = tint->m[i] * ((i % 4 == 3) ? 255.0f : 1.0f);

	for (int hy = dst.top; hy < dst.bottom; hy++) {
		const int ly = hy / S;
		const byte *s = &art->rgba[((hy - y0) * art->width + (dst.left - x0)) * 4];
		uint32 *d = _hires + hy * _screenW + dst.left;
		for (int hx = dst.left; hx < dst.right; hx++, s += 4, d++) {
			const byte a = s[3];
			if (!a)
				continue;
			const int lx = hx / S;
			if (inWindow(lx, ly))
				continue;
			// something in front on the priority screen hides the sprite
			if (rec.priority < screen->getPriority(lx, ly))
				continue;
			// a pixel that was a replaced sprite but has since been drawn over
			// (a text box, another actor) also hides it
			if (_sprites->ownerAt(lx, ly) && !_sprites->isOwned(lx, ly, _bmp[ly * _lowW + lx]))
				continue;
			byte sr = s[0], sg = s[1], sb = s[2];
			if (tint) {
				sr = (byte)CLIP<float>(tm[0] * s[0] + tm[1] * s[1] + tm[2] * s[2] + tm[3], 0.0f, 255.0f);
				sg = (byte)CLIP<float>(tm[4] * s[0] + tm[5] * s[1] + tm[6] * s[2] + tm[7], 0.0f, 255.0f);
				sb = (byte)CLIP<float>(tm[8] * s[0] + tm[9] * s[1] + tm[10] * s[2] + tm[11], 0.0f, 255.0f);
			}
			if (a == 255) {
				*d = _format.RGBToColor(sr, sg, sb);
			} else {
				byte r, g, b;
				_format.colorToRGB(*d, r, g, b);
				r = (sr * a + r * (255 - a)) / 255;
				g = (sg * a + g * (255 - a)) / 255;
				b = (sb * a + b * (255 - a)) / 255;
				*d = _format.RGBToColor(r, g, b);
			}
		}
	}
}

void HiResSpriteDriver::scriptedRun() {
	if (!_ready || _inScriptedRun)
		return;
	_inScriptedRun = true;
	runScript();
	_inScriptedRun = false;
}

void HiResSpriteDriver::runScript() {
	const uint32 now = g_system->getMillis() - _startTime;

	while (_nextKey < _keys.size() && _keys[_nextKey].at <= now) {
		const Common::String &what = _keys[_nextKey].what;
		Common::String text;
		Common::KeyCode code = Common::KEYCODE_INVALID;
		if (what == "esc") code = Common::KEYCODE_ESCAPE;
		else if (what == "enter") code = Common::KEYCODE_RETURN;
		else if (what == "space") code = Common::KEYCODE_SPACE;
		else if (what == "up") code = Common::KEYCODE_UP;
		else if (what == "down") code = Common::KEYCODE_DOWN;
		else if (what == "left") code = Common::KEYCODE_LEFT;
		else if (what == "right") code = Common::KEYCODE_RIGHT;
		else if (what.hasPrefix("text=")) text = Common::String(what.c_str() + 5);
		Common::EventManager *em = g_system->getEventManager();
		int mx, my;
		if (what.hasPrefix("choose=")) {
			// click the "Do what?" row with this text (a test of what the bar offers)
			Common::Point hi;
			if (g_verbBar && g_verbBar->menuRowAt(Common::String(what.c_str() + 7), hi)) {
				Common::Event ev;
				ev.mouse = hi;
				ev.type = Common::EVENT_LBUTTONDOWN;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONUP;
				em->pushEvent(ev);
				debug(1, "HiRes: scripted choose '%s' at %u ms", what.c_str() + 7, now);
			}
			_nextKey++;
			continue;
		}
		if ((what.hasPrefix("move=") || what.hasPrefix("click=") || what.hasPrefix("rclick=")) &&
		    sscanf(strchr(what.c_str(), '=') + 1, "%d,%d", &mx, &my) == 2) {
			// mouse in 4x screen coordinates: move there, and click (left or right)
			g_system->warpMouse(mx, my);
			Common::Event ev;
			ev.type = Common::EVENT_MOUSEMOVE;
			ev.mouse = Common::Point(mx, my);
			em->pushEvent(ev);
			if (!what.hasPrefix("move=")) {
				const bool right = what.hasPrefix("rclick=");
				ev.type = right ? Common::EVENT_RBUTTONDOWN : Common::EVENT_LBUTTONDOWN;
				em->pushEvent(ev);
				ev.type = right ? Common::EVENT_RBUTTONUP : Common::EVENT_LBUTTONUP;
				em->pushEvent(ev);
			}
			debug(1, "HiRes: scripted mouse '%s' at %u ms", what.c_str(), now);
			_nextKey++;
			continue;
		}
		if (code == Common::KEYCODE_INVALID && text.empty())
			text = what;

		if (code != Common::KEYCODE_INVALID) {
			Common::Event ev;
			ev.type = Common::EVENT_KEYDOWN;
			ev.kbd = Common::KeyState(code, code == Common::KEYCODE_RETURN ? Common::ASCII_RETURN :
				code == Common::KEYCODE_ESCAPE ? Common::ASCII_ESCAPE : code == Common::KEYCODE_SPACE ? ' ' : 0);
			em->pushEvent(ev);
			ev.type = Common::EVENT_KEYUP;
			em->pushEvent(ev);
		}
		for (uint i = 0; i < text.size(); i++) {
			Common::Event ev;
			ev.type = Common::EVENT_KEYDOWN;
			const char ch = text[i];
			ev.kbd = Common::KeyState((Common::KeyCode)(ch >= 'A' && ch <= 'Z' ? ch - 'A' + 'a' : ch), ch);
			em->pushEvent(ev);
			ev.type = Common::EVENT_KEYUP;
			em->pushEvent(ev);
		}
		debug(1, "HiRes: scripted key '%s' at %u ms", what.c_str(), now);
		_nextKey++;
	}

	if (!_shotDir.empty() && (now - _lastShot >= _shotInterval || _shotCount == 0)) {
		_lastShot = now;
		writeShot();
	}

	if (_quitAt && now >= _quitAt && !_quitSent) {
		_quitSent = true;
		Engine::quitGame();
	}
}

void HiResSpriteDriver::writeShot() {
	_shotCount++;
	Graphics::Surface hi;
	hi.init(_screenW, _screenH, _screenW * 4, _hires, _format);
	Common::DumpFile f;
	if (f.open(Common::Path(Common::String::format("%s/shot_%04d.png", _shotDir.c_str(), _shotCount)), true)) {
		Graphics::Surface *rgb = hi.convertTo(Graphics::PixelFormat::createFormatRGB24());
		Image::writePNG(f, *rgb);
		rgb->free();
		delete rgb;
		f.finalize();
		f.close();
	}
	Graphics::Surface lo;
	lo.init(_lowW, _lowH, _lowW, _bmp, Graphics::PixelFormat::createFormatCLUT8());
	if (f.open(Common::Path(Common::String::format("%s/low_%04d.png", _shotDir.c_str(), _shotCount)), true)) {
		Image::writePNG(f, lo, _pal, 256);
		f.finalize();
		f.close();
	}
}

void HiResSpriteDriver::replaceCursor(const void *cursor, uint w, uint h, int hotspotX, int hotspotY, uint32 keycolor) {
	GFXDRV_ASSERT_READY;
	_cursor.resize(w * S * h * S);
	const byte *src = (const byte *)cursor;
	for (uint y = 0; y < h * S; y++)
		for (uint x = 0; x < w * S; x++)
			_cursor[y * w * S + x] = src[(y / S) * w + x / S];
	_gameCurW = w * S;
	_gameCurH = h * S;
	_gameCurHotX = hotspotX * S;
	_gameCurHotY = hotspotY * S;
	_gameCurKey = keycolor;
	if (!_verbCursor)
		applyCursor();
}

void HiResSpriteDriver::applyCursor() {
	if (!_verbCursor) {
		if (_cursor.empty())
			return;
		CursorMan.replaceCursor(_cursor.data(), _gameCurW, _gameCurH, _gameCurHotX, _gameCurHotY, _gameCurKey);
		CursorMan.replaceCursorPalette(_pal, 0, 256);
		return;
	}
	// the verb cursor, in the screen's own format with a key colour for the see-through pixels
	const VerbBar::Image &img = _verbCursor->img;
	const int bpp = _screenFormat.bytesPerPixel;
	const uint32 key = _screenFormat.RGBToColor(255, 0, 255);
	_verbCursorPixels.resize(img.w * img.h * bpp);
	for (int i = 0; i < img.w * img.h; i++) {
		const byte *s = &img.rgba[i * 4];
		uint32 c = key;
		if (s[3] >= 128) {
			c = _screenFormat.RGBToColor(s[0], s[1], s[2]);
			if (c == key)
				c = _screenFormat.RGBToColor(255, 0, 247);
		}
		if (bpp == 2)
			((uint16 *)_verbCursorPixels.data())[i] = (uint16)c;
		else
			((uint32 *)_verbCursorPixels.data())[i] = c;
	}
	CursorMan.replaceCursor(_verbCursorPixels.data(), img.w, img.h, _verbCursor->hotX, _verbCursor->hotY, key, &_screenFormat);
}

void HiResSpriteDriver::updateVerbBar(const Common::Point &hi) {
	g_verbBar->mouseAt(hi);
	Common::Rect dirty;
	if (g_verbBar->takeDirty(dirty))
		refresh(dirty);
	const VerbBar::Cursor *want = g_verbBar->wantedCursor();
	if (want != _verbCursor) {
		_verbCursor = want;
		applyCursor();
	}
}

void HiResSpriteDriver::replaceMacCursor(const Graphics::Cursor *) {
	error("HiResSpriteDriver::replaceMacCursor(): not supported");
}

Common::Point HiResSpriteDriver::getMousePos() const {
	// The engine polls the mouse every game cycle, even when nothing on
	// screen changes, so the scripted keys and timed shots run from here too.
	const_cast<HiResSpriteDriver *>(this)->scriptedRun();
	Common::Point p = GfxDriver::getMousePos();
	if (g_verbBar && _ready)
		const_cast<HiResSpriteDriver *>(this)->updateVerbBar(p);
	Common::Rect fading;
	if (_ready && _sprites->tintFading(fading))
		const_cast<HiResSpriteDriver *>(this)->refresh(fading); // keep a light change fading in
	return Common::Point(p.x / S, p.y / S);
}

void HiResSpriteDriver::setMousePos(const Common::Point &pos) const {
	g_system->warpMouse(pos.x * S, pos.y * S);
}

void HiResSpriteDriver::setShakePos(int shakeXOffset, int shakeYOffset) const {
	g_system->setShakePos(shakeXOffset * S, shakeYOffset * S);
}

void HiResSpriteDriver::clearRect(const Common::Rect &r) const {
	GfxDriver::clearRect(Common::Rect(r.left * S, r.top * S, r.right * S, r.bottom * S));
}

void HiResSpriteDriver::copyCurrentBitmap(byte *dest, uint32 size) const {
	GFXDRV_ASSERT_READY;
	memcpy(dest, _bmp, MIN<uint32>(size, _lowW * _lowH));
}

void HiResSpriteDriver::copyCurrentPalette(byte *dest, int start, int num) const {
	memcpy(dest + start * 3, _pal + start * 3, num * 3);
}

GfxDriver *createHiResSpriteDriver(HiResSprites *sprites, uint16 width, uint16 height) {
	return new HiResSpriteDriver(sprites, width, height);
}

} // End of namespace Sci
