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
#include "audio/mixer_intern.h"
#include "common/algorithm.h"
#include "common/config-manager.h"
#include "common/debug.h"
#include "common/events.h"
#include "common/file.h"
#include "common/fs.h"
#include "common/system.h"
#include "engines/engine.h"
#include "engines/util.h"
#include "graphics/blit.h"
#include "graphics/cursorman.h"
#include "graphics/font.h"
#include "graphics/fonts/ttf.h"
#include "graphics/palette.h"
#include "graphics/pixelformat.h"
#include "graphics/surface.h"
#include "image/png.h"

#include "sci/sci.h"
#include "sci/console.h"
#include "sci/engine/kernel.h"
#include "sci/engine/script.h"
#include "sci/engine/seg_manager.h"
#include "sci/engine/selector.h"
#include "sci/engine/state.h"
#include "sci/graphics/animate.h"
#include "sci/graphics/helpers.h"
#include "sci/graphics/drivers/gfxdriver_intern.h"
#include "sci/graphics/hires.h"
#include "sci/graphics/palette16.h"
#include "sci/graphics/ports.h"
#include "sci/graphics/screen.h"
#include "sci/graphics/verbbar.h"
#include "sci/graphics/videopipe.h"
#include "sci/parser/vocabulary.h"

#include <stdlib.h>

// every frame goes through here pixel by pixel (4 million of them): fast even in a build without -O
#if defined(__GNUC__) && !defined(__OPTIMIZE__)
#pragma GCC optimize("O2")
#endif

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
	if (const char *set = envOrNull("SCI_HIRES_ART")) {
		_artSet = CLIP<int>(atoi(set), 0, kArtSets - 1);
		_artSetFixed = true;
	} else if (ConfMan.hasKey("hires_art")) {
		_artSet = CLIP<int>(ConfMan.getInt("hires_art"), 0, kArtSets - 1);
	}
	loadViewTints();
}

void hiResRedrawAll(); // after the driver class

void HiResSprites::nextArtSet() {
	static const char *const names[kArtSets] = { "Original art", "Painted art (Juggernaut)", "Pixel art (Klein)" };
	_artSet = (_artSet + 1) % kArtSets;
	debug(1, "HiRes: art set %d: %s", _artSet, names[_artSet]);
	if (_picShown)
		_picArt = findPicture(_picId, loadSet());
	if (!_artSetFixed) {
		ConfMan.setInt("hires_art", _artSet, Common::ConfigManager::kApplicationDomain);
		ConfMan.flushToDisk();
	}
	hiResRedrawAll();
	g_system->displayMessageOnOSD(Common::U32String(names[_artSet]));
}

const HiResSprites::Replacement *HiResSprites::artFor(const Record &rec) {
	if (rec.artSet != loadSet()) {
		rec.artSet = loadSet();
		rec.art = findReplacement(rec.artKey, rec.artSet);
	}
	return rec.art;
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
	f.close();
	// The klein art's own light for the same variants (lines as above, only "tint" counts)
	Common::FSNode kleinNode{Common::Path(_dir + "/klein/views.txt")};
	if (!kleinNode.exists() || !f.open(kleinNode))
		return;
	while (!f.eos()) {
		int variant, base;
		Tint t;
		if (sscanf(f.readLine().c_str(), "tint %d %d %f %f %f %f %f %f %f %f %f %f %f %f", &variant, &base, &t.m[0], &t.m[1],
		           &t.m[2], &t.m[3], &t.m[4], &t.m[5], &t.m[6], &t.m[7], &t.m[8], &t.m[9], &t.m[10], &t.m[11]) == 14)
			_variantTintKlein[variant] = t;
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

namespace {

/** Box blur in place, radius r, separable (a running sum along rows, then columns). */
void boxBlur(Common::Array<float> &v, int w, int h, int r) {
	Common::Array<float> tmp(v.size());
	const float n = 2.0f * r + 1.0f;
	for (int y = 0; y < h; y++) {
		const float *row = &v[y * w];
		float sum = 0;
		for (int x = -r - 1; x < r; x++)
			sum += row[CLIP(x, 0, w - 1)];
		for (int x = 0; x < w; x++) {
			sum += row[MIN(x + r, w - 1)] - row[MAX(x - r - 1, 0)];
			tmp[y * w + x] = sum / n;
		}
	}
	for (int x = 0; x < w; x++) {
		float sum = 0;
		for (int y = -r - 1; y < r; y++)
			sum += tmp[CLIP(y, 0, h - 1) * w + x];
		for (int y = 0; y < h; y++) {
			sum += tmp[MIN(y + r, h - 1) * w + x] - tmp[MAX(y - r - 1, 0) * w + x];
			v[y * w + x] = sum / n;
		}
	}
}

/** Smooth value noise in -1..1, cells of the given size, the same for the same seed. */
float valueNoise(float x, float y, float cell, uint32 seed) {
	const int ix = (int)floorf(x / cell), iy = (int)floorf(y / cell);
	const float fx = x / cell - ix, fy = y / cell - iy;
	auto at = [seed](int cx, int cy) {
		uint32 h = seed ^ ((uint32)cx * 374761393u) ^ ((uint32)cy * 668265263u);
		h = (h ^ (h >> 13)) * 1274126177u;
		return ((h ^ (h >> 16)) & 0xFFFF) / 32767.5f - 1.0f;
	};
	const float sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
	const float top = at(ix, iy) + (at(ix + 1, iy) - at(ix, iy)) * sx;
	const float bot = at(ix, iy + 1) + (at(ix + 1, iy + 1) - at(ix, iy + 1)) * sx;
	return top + (bot - top) * sy;
}

} // End of anonymous namespace

void HiResSprites::shadeFlatAreas(Replacement *art, uint16 picId) {
	// Large flat areas of a room painting (a floor of plain tiles, a wall) get a little depth: darker
	// into the corners along the ink lines that bound them, and a slow, faint light and dark across
	// them. Busy, detailed parts and the ink itself are left as painted. SCI_HIRES_FLATSHADE=0: off.
	const int w = art->width, h = art->height;
	Common::Array<float> lum(w * h), ink(w * h), busy(w * h);
	for (int i = 0; i < w * h; i++) {
		const byte *p = &art->rgba[i * 4];
		lum[i] = (p[0] * 0.299f + p[1] * 0.587f + p[2] * 0.114f);
		ink[i] = lum[i] < 45.0f ? 1.0f : 0.0f;
	}
	for (int y = 0; y < h; y++)
		for (int x = 0; x < w; x++) {
			const int i = y * w + x;
			const float gx = x + 1 < w ? ABS(lum[i + 1] - lum[i]) : 0.0f;
			const float gy = y + 1 < h ? ABS(lum[i + w] - lum[i]) : 0.0f;
			busy[i] = (gx + gy > 10.0f && !ink[i]) ? 1.0f : 0.0f; // texture, not an ink line's edge
		}
	// ink lines' own edges are not texture: only count change away from ink
	Common::Array<float> nearInk(ink);
	boxBlur(nearInk, w, h, 2);
	for (int i = 0; i < w * h; i++)
		if (nearInk[i] > 0.0f)
			busy[i] = 0.0f;
	boxBlur(busy, w, h, 10);
	Common::Array<float> occl(ink);
	boxBlur(occl, w, h, 7);
	boxBlur(occl, w, h, 7);

	for (int y = 0; y < h; y++)
		for (int x = 0; x < w; x++) {
			const int i = y * w + x;
			if (ink[i])
				continue;
			// dark colours are left alone (near the ink threshold the change would speckle them)
			const float flat = CLIP(1.0f - busy[i] * 6.0f, 0.0f, 1.0f) * CLIP((lum[i] - 55.0f) / 50.0f, 0.0f, 1.0f);
			if (flat <= 0.0f)
				continue;
			const float noise = valueNoise((float)x, (float)y, 190.0f, picId * 2654435761u) * 0.6f +
			                    valueNoise((float)x, (float)y, 70.0f, picId * 40503u + 7u) * 0.4f;
			const float f = 1.0f - flat * (CLIP(occl[i] * 1.6f, 0.0f, 0.42f) - noise * 0.06f);
			byte *p = &art->rgba[i * 4];
			for (int c = 0; c < 3; c++)
				p[c] = (byte)CLIP<float>(p[c] * f + 0.5f, 0.0f, 255.0f);
		}
}

const HiResSprites::Replacement *HiResSprites::findPicture(uint16 picId, byte artSet) {
	if (_picCache[artSet].contains(picId))
		return _picCache[artSet][picId];
	const char *sub = artSet == kArtKlein ? "/klein" : "";
	Replacement *art = loadPng(Common::String::format("%s%s/pic_%03d.png", _dir.c_str(), sub, picId));
	if (art && (art->width != _width * kScale || art->height != _height * kScale)) {
		warning("HiRes: pic_%03d.png must be %dx%d, ignored", picId, _width * kScale, _height * kScale);
		art = nullptr;
	}
	if (art && artSet == kArtPainted) { // (pixel art keeps its own flat colours)
		const char *flatShade = envOrNull("SCI_HIRES_FLATSHADE");
		if (!flatShade || atoi(flatShade) != 0) {
			const uint32 t0 = g_system->getMillis();
			shadeFlatAreas(art, picId);
			debug(1, "HiRes: shaded pic_%03d's flat areas in %u ms", picId, g_system->getMillis() - t0);
		}
	}
	const Replacement *found = (!art && artSet == kArtKlein) ? findPicture(picId, kArtPainted) : art;
	_picCache[artSet][picId] = found;
	return found;
}

const Common::Array<byte> &HiResSprites::pictureDetail() {
	if (!_picArt || _detailOf == _picArt)
		return _detail;
	_detailOf = _picArt;
	_detailSerial++;
	const int w = _picArt->width, h = _picArt->height;
	const bool klein = _artSet == kArtKlein && _picArt != findPicture(_picId, kArtPainted);
	Replacement *big = loadPng(Common::String::format("%s%s/pic_%03d_2x.png", _dir.c_str(), klein ? "/klein" : "", _picId));
	if (big) {
		_owned.pop_back(); // (kept here for this room only: 16 MB each)
		const bool ok = big->width == w * kOut && big->height == h * kOut;
		if (ok)
			_detail = big->rgba;
		else
			warning("HiRes: pic_%03d_2x.png must be %dx%d, ignored", _picId, w * kOut, h * kOut);
		delete big;
		if (ok)
			return _detail;
	}
	// no detailed one: the 4x picture, enlarged with soft steps (each new pixel 9:3:3:1 of the nearest four)
	_detail.resize(w * kOut * h * kOut * 4);
	const byte *src = _picArt->rgba.data();
	byte *d = _detail.data();
	for (int y = 0; y < h * kOut; y++) {
		const byte *rowA = src + (y / 2) * w * 4;
		const byte *rowB = src + CLIP(y / 2 + ((y & 1) ? 1 : -1), 0, h - 1) * w * 4;
		for (int x = 0; x < w * kOut; x++, d += 4) {
			const int a = (x / 2) * 4, b = CLIP(x / 2 + ((x & 1) ? 1 : -1), 0, w - 1) * 4;
			for (int c = 0; c < 3; c++)
				d[c] = (rowA[a + c] * 9 + rowA[b + c] * 3 + rowB[a + c] * 3 + rowB[b + c] + 8) >> 4;
			d[3] = 255;
		}
	}
	return _detail;
}

void HiResSprites::pictureDrawn(uint16 picId, bool addToFlag, const Common::Rect &picRect) {
	if (_logDraws)
		debug(1, "HiRes: picture %d%s", picId, addToFlag ? " (added)" : "");
	if (addToFlag || !_screen)
		return; // an overlay: pixels it changed no longer match the snapshot and stay as drawn

	_picArt = findPicture(picId, loadSet());
	_picShown = true;
	_picSerial++;
	_picId = picId;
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
		// the control screen (0-15 x 17), where the walls and walk areas are
		for (int16 y = 0; y < _height; y++)
			for (int16 x = 0; x < _width; x++)
				prio[y * _width + x] = _screen->getControl(x, y);
		s.init(_width, _height, _width, prio.data(), Graphics::PixelFormat::createFormatCLUT8());
		Common::DumpFile f3;
		if (f3.open(Common::Path(Common::String::format("%s/pic_%03d_control.png", _dumpPicsDir.c_str(), picId)), true)) {
			Image::writePNG(f3, s, grey, 256);
			f3.finalize();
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

const HiResSprites::Replacement *HiResSprites::findReplacement(uint32 key, byte artSet) {
	Common::HashMap<uint32, const Replacement *>::const_iterator it = _cache[artSet].find(key);
	if (it != _cache[artSet].end())
		return it->_value;

	const Replacement *art = loadPng(Common::String::format("%s%s/view_%03d/loop_%02d_cel_%02d.png", _dir.c_str(),
		artSet == kArtKlein ? "/klein" : "", key >> 16, (key >> 8) & 0xFF, key & 0xFF));
	// (only cels the painted set has are tracked at all, so the pixel art set can add to it but not extend it)
	if (!art && artSet == kArtKlein)
		art = findReplacement(key, kArtPainted);
	else if (art) {
		const Replacement *fine = loadPng(Common::String::format("%s%s/view_%03d/loop_%02d_cel_%02d_2x.png", _dir.c_str(),
			artSet == kArtKlein ? "/klein" : "", key >> 16, (key >> 8) & 0xFF, key & 0xFF));
		if (fine && fine->width == art->width * kOut && fine->height == art->height * kOut)
			const_cast<Replacement *>(art)->fine = fine;
		else if (fine)
			warning("HiRes: view_%03d loop %d cel %d: the _2x picture must be %dx%d, ignored", key >> 16, (key >> 8) & 0xFF,
				key & 0xFF, art->width * kOut, art->height * kOut);
	}
	_cache[artSet][key] = art;
	return art;
}

uint16 HiResSprites::beginCel(uint16 viewId, int16 loopNo, int16 celNo, const Common::Rect &screenRect, byte priority,
                              const Common::Rect &limit) {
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
			target = _artSet == kArtKlein && _variantTintKlein.contains(viewId) ? _variantTintKlein[viewId] : _variantTint[viewId];
		}
	} else if (_tintState.contains(viewId)) {
		tintKey = viewId; // the base itself: back to its own colours
	}
	const uint32 artKey = ((uint32)artView << 16) | ((loopNo & 0xFF) << 8) | (celNo & 0xFF);
	const Replacement *art = findReplacement(artKey, loadSet());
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
	rec.limit = limit;
	rec.priority = priority;
	rec.art = art;
	rec.artSet = loadSet();
	rec.artKey = artKey;
	rec.tintKey = tintKey;
	rec.groundShadow = drawingActor;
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
// Box text, kept for the clear font
// ---------------------------------------------------------------------------

namespace {

struct TextBlock {
	Common::Rect rect;    // the box's text as the game drew it (screen)
	int align;            // SCI_TEXT16_ALIGNMENT_*: -1 right, 0 left, 1 centre
	Common::String text;  // all of it, as the game had it (its own line breaks kept)
	byte pen;
	int16 lineH;          // the game font's line height
	uint32 hash;          // of the screen pixels under rect just after drawing
	int cell = 0;         // laid out (on first drawing): the clear font's size and its lines
	Common::Array<Common::String> lines;
};

Common::Array<TextBlock> g_textBlocks;

template<typename Pixel>
uint32 hashPixels(const Common::Rect &r, Pixel pixel) {
	uint32 h = 2166136261u;
	for (int16 y = r.top; y < r.bottom; y++)
		for (int16 x = r.left; x < r.right; x++)
			h = (h ^ pixel(x, y)) * 16777619u;
	return h;
}

} // End of anonymous namespace

class HiResSpriteDriver;
static HiResSpriteDriver *g_hiresDriver = nullptr;
void hiResTextRedraw(const Common::Rect &r); // after the driver class

void hiResTextBlock(const Common::Rect &rect, const Common::String &text, int align, byte penColor, int16 lineHeight) {
	if (!g_hiresSprites || !g_sci || !g_sci->_gfxScreen || text.empty())
		return;
	GfxScreen *screen = g_sci->_gfxScreen;
	Common::Rect r = rect;
	r.clip(Common::Rect(0, 0, screen->getWidth(), screen->getHeight()));
	if (r.isEmpty() || r != rect)
		return;
	TextBlock block;
	block.rect = rect;
	block.align = align;
	block.text = text;
	block.pen = penColor;
	block.lineH = MAX<int16>(lineHeight, 1);
	block.hash = hashPixels(rect, [screen](int16 x, int16 y) { return (uint32)screen->getVisual(x, y); });
	// a box drawn over an older one replaces it
	for (uint i = 0; i < g_textBlocks.size();) {
		if (g_textBlocks[i].rect.intersects(rect))
			g_textBlocks.remove_at(i);
		else
			i++;
	}
	if (g_textBlocks.size() >= 32)
		g_textBlocks.remove_at(0);
	g_textBlocks.push_back(block);
	// text shown line by line (a dialog's button) is on screen already: show it in the clear font now
	hiResTextRedraw(rect);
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
	/** Box text just laid out over what's on screen already: show it in the clear font. */
	void redrawText(const Common::Rect &r);
	void redrawAll() { if (_ready) refresh(Common::Rect(0, 0, _lowW, _lowH)); }

private:
	enum { S = HiResSprites::kScale };

	enum { O = HiResSprites::kOut };

	void refresh(Common::Rect r);
	void enlarge(const Common::Rect &hi);
	/** A shadow falls on the composed pixel at idx: keep/255 of its light stays. */
	void darken(int idx, int keep) {
		byte r, g, b;
		const uint32 old = _hires[idx];
		_format.colorToRGB(old, r, g, b);
		_hires[idx] = _format.RGBToColor(r * keep / 255, g * keep / 255, b * keep / 255);
		if (_bgLight[idx] && old == _bgPix[idx]) { // still the bare background: its detail darkens alike
			_bgPix[idx] = _hires[idx];
			_bgLight[idx] = MAX(1, _bgLight[idx] * keep / 255);
		}
		if (_fineSet[idx] && old == _finePix[idx]) { // a fine sprite's pixels too
			_finePix[idx] = _hires[idx];
			for (int k = 0; k < O * O; k++) {
				uint32 &c = _fineCol[idx * O * O + k];
				_format.colorToRGB(c, r, g, b);
				c = _format.RGBToColor(r * keep / 255, g * keep / 255, b * keep / 255);
			}
		}
	}
	void updateDetail();
	/** The O x O screen pixels a composed pixel stands for just now. */
	void finePixels(int idx, uint32 *out) const;
	void compose(const Common::Rect &r);
	void drawRecord(const HiResSprites::Record &rec, const Common::Rect &clipHi);
	void drawGroundShadow(const HiResSprites::Record &rec, const Common::Rect &clipHi);
	void scriptedRun();
	void runScript();
	void writeShot();
	void writeVideoFrames(uint32 count);
	void updateVerbBar(const Common::Point &hi);
	void applyCursor();
	bool inWindow(int x, int y) const {
		for (uint i = 0; i < _windows.size(); i++) {
			const Common::Rect &w = _windows[i];
			if (!w.contains(x, y))
				continue;
			// the frame's 1-pixel shadow starts a pixel in: its top-right and bottom-left corners
			// are left undrawn by the game, so the room shows there
			if ((x == w.right - 1 && y == w.top) || (x == w.left && y == w.bottom - 1))
				continue;
			return true;
		}
		return false;
	}
	Common::Array<Common::Rect> _windows; // open game windows, gathered at each compose
	uint _loggedWindows = 0;

	// box text redrawn in a clear TrueType font (<dir>/ui/text.ttf), one size per SCI font height
	void drawTextLines(const Common::Rect &r, const Common::Rect &clipHi);
	bool layOut(TextBlock &block, int w, int h);
	const Graphics::Font *textFont(int cellH);
	Common::HashMap<int, Graphics::Font *> _textFonts;
	bool _textFontMissing = false;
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
	// where the frame is the room's background: its light (255 = full, 0 = something else was drawn) and the
	// colour it left there, so whatever is painted over it later shows by the difference
	Common::Array<byte> _bgLight;
	Common::Array<uint32> _bgPix;
	Common::Array<uint32> _detail; // the background at the screen's resolution, in _format
	uint32 _detailSerial = 0;
	// where a sprite with a picture at the screen's resolution was drawn: its O x O pixels per composed one, and
	// the colour it left in the composed frame (whatever is drawn over it later shows by the difference)
	Common::Array<byte> _fineSet;
	Common::Array<uint32> _finePix, _fineCol;
	Common::Array<uint32> _out;    // the frame as shown, O x the 4x one
	byte *_push;        // conversion buffer when the screen format differs
	byte _pal[256 * 3];
	uint32 _pal32[256];
	Common::Array<byte> _cursor;

	// Headless test support (environment variables, all optional):
	//  SCI_HIRES_SHOTS=<folder>  save shot_NNNN.png (4x) and low_NNNN.png every SCI_HIRES_SHOT_MS (1000)
	//  SCI_HIRES_KEYS="ms:key;ms:key"  press keys at those times (esc, enter, space, up, down, left, right,
	//                                  text=<words> types the words, any other single character)
	//  SCI_HIRES_QUIT_MS=<ms>    quit after that long
	//  SCI_HIRES_VIDEO=<file.mp4>  record the screen (with the mouse pointer) at SCI_HIRES_VIDEO_FPS (30)
	//                              by piping frames into ffmpeg (SCI_HIRES_FFMPEG, else "ffmpeg" on the PATH)
	Common::String _shotDir;
	VideoPipe *_video = nullptr;
	uint32 _videoPicSerial = 0;
	Common::DumpFile _videoAudio;   // <video>.pcm: s16le stereo at the mixer's rate, 1/fps s per frame
	uint32 _audioRate = 0;
	uint64 _audioFrames = 0;
	Common::Array<byte> _audioBuf;
	uint32 _videoFps = 30, _videoFrames = 0;
	Common::Array<uint32> _videoBuf;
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
	g_hiresDriver = this;
}

HiResSpriteDriver::~HiResSpriteDriver() {
	if (g_hiresDriver == this)
		g_hiresDriver = nullptr;
	if (_audioRate) {
		static_cast<Audio::MixerImpl *>(g_system->getMixer())->setExternalClock(false);
		_videoAudio.finalize();
		_videoAudio.close();
	}
	if (_video) {
		videoPipeClose(_video);
		debug(1, "HiRes: video closed after %u frames", _videoFrames);
	}
	for (Common::HashMap<int, Graphics::Font *>::iterator i = _textFonts.begin(); i != _textFonts.end(); ++i)
		delete i->_value;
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

		initGraphics(_screenW * O, _screenH * O, &chosen);
		_screenFormat = g_system->getScreenFormat();
		if (_screenFormat.bytesPerPixel < 2)
			error("HiRes sprites: could not get an RGB screen");
		debug(1, "HiRes: %dx%d screen, %d bytes per pixel", _screenW * O, _screenH * O, _screenFormat.bytesPerPixel);

		_bmp = new byte[_lowW * _lowH]();
		_hires = new uint32[_screenW * _screenH]();
		_bgLight.resize(_screenW * _screenH);
		_bgPix.resize(_screenW * _screenH);
		_fineSet.resize(_screenW * _screenH);
		_finePix.resize(_screenW * _screenH);
		_fineCol.resize(_screenW * _screenH * O * O);
		_out.resize(_screenW * O * _screenH * O);
		if (_screenFormat != _format)
			_push = new byte[_screenW * O * _screenH * O * _screenFormat.bytesPerPixel]();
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
		if (const char *video = envOrNull("SCI_HIRES_VIDEO")) {
			if (const char *fps = envOrNull("SCI_HIRES_VIDEO_FPS"))
				_videoFps = CLIP(atoi(fps), 1, 60);
			const char *ffmpeg = envOrNull("SCI_HIRES_FFMPEG");
			// the composed frame's byte order in memory (createFormatRGBA32 depends on the endianness)
			const uint32 probe = _format.RGBToColor(1, 2, 3);
			const byte *pb = (const byte *)&probe;
			const char *pixFmt = pb[0] == 1 ? "rgba" : pb[1] == 1 ? "argb" : pb[3] == 1 ? "abgr" : "bgra";
			const Common::String cmd = Common::String::format(
				"\"%s\" -loglevel error -y -f rawvideo -pix_fmt %s -s %dx%d -r %u -i - "
				"-c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -movflags +faststart \"%s\"",
				ffmpeg ? ffmpeg : "ffmpeg", pixFmt, _screenW, _screenH, _videoFps, video);
			_video = videoPipeOpen(cmd.c_str());
			if (!_video)
				warning("HiRes: could not start %s", cmd.c_str());
			else
				debug(1, "HiRes: recording video to %s at %u fps", video, _videoFps);
			// the sound, mixed on the video's clock (the sound device itself goes quiet)
			Audio::MixerImpl *mixer = static_cast<Audio::MixerImpl *>(g_system->getMixer());
			if (_video && mixer && _videoAudio.open(Common::Path(Common::String(video) + ".pcm"), true)) {
				_audioRate = mixer->getOutputRate();
				mixer->setExternalClock(true);
				debug(1, "HiRes: recording sound to %s.pcm (%u Hz stereo s16le)", video, _audioRate);
			}
		}
		_startTime = g_system->getMillis();
		debug(1, "HiRes: test clock starts %u ms after the backend's", _startTime); // lines a disk-audio track up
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
	r.grow(MAX<int>(HiResSprites::kMaxSpill, HiResSprites::kWindowShadow)); // sprite spill, a window's shadow
	r.clip(Common::Rect(0, 0, _lowW, _lowH));
	if (r.isEmpty())
		return;
	compose(r);
	if (g_verbBar)
		g_verbBar->draw(_hires, _screenW, _format, Common::Rect(r.left * S, r.top * S, r.right * S, r.bottom * S));
	enlarge(Common::Rect(r.left * S, r.top * S, r.right * S, r.bottom * S));
	const int F = S * O, outPitch = _screenW * O * 4;
	const uint32 *src = _out.data() + r.top * F * _screenW * O + r.left * F;
	if (_push) {
		const int bpp = _screenFormat.bytesPerPixel;
		Graphics::crossBlit(_push, (const byte *)src, r.width() * F * bpp, outPitch, r.width() * F, r.height() * F, _screenFormat, _format);
		g_system->copyRectToScreen(_push, r.width() * F * bpp, r.left * F, r.top * F, r.width() * F, r.height() * F);
	} else {
		g_system->copyRectToScreen(src, outPitch, r.left * F, r.top * F, r.width() * F, r.height() * F);
	}
	scriptedRun();
}

void HiResSpriteDriver::updateDetail() {
	const Common::Array<byte> &detail = _sprites->pictureDetail();
	if (_sprites->detailSerial() == _detailSerial)
		return;
	_detailSerial = _sprites->detailSerial();
	_detail.resize(detail.size() / 4);
	const byte *s = detail.data();
	for (uint i = 0; i < _detail.size(); i++, s += 4)
		_detail[i] = _format.RGBToColor(s[0], s[1], s[2]);
}

void HiResSpriteDriver::finePixels(int idx, uint32 *out) const {
	const uint32 col = _hires[idx];
	if (_fineSet[idx] && col == _finePix[idx]) {
		for (int k = 0; k < O * O; k++)
			out[k] = _fineCol[idx * O * O + k];
		return;
	}
	const int light = _bgLight[idx];
	const bool bg = light && col == _bgPix[idx] && _detail.size() == _out.size();
	const int pitch = _screenW * O;
	const int at = (idx / _screenW) * O * pitch + (idx % _screenW) * O;
	for (int k = 0; k < O * O; k++) {
		out[k] = bg ? _detail[at + (k / O) * pitch + k % O] : col;
		if (bg && light < 255) {
			byte r, g, b;
			_format.colorToRGB(out[k], r, g, b);
			out[k] = _format.RGBToColor(r * light / 255, g * light / 255, b * light / 255);
		}
	}
}

void HiResSpriteDriver::enlarge(const Common::Rect &hi) {
	updateDetail();
	const bool haveDetail = _detail.size() == _out.size();
	const int pitch = _screenW * O;
	for (int y = hi.top; y < hi.bottom; y++) {
		int idx = y * _screenW + hi.left;
		int o = y * O * pitch + hi.left * O;
		for (int x = hi.left; x < hi.right; x++, idx++, o += O) {
			const uint32 col = _hires[idx];
			if (_fineSet[idx] && col == _finePix[idx]) {
				for (int k = 0; k < O * O; k++)
					_out[o + (k / O) * pitch + k % O] = _fineCol[idx * O * O + k];
				continue;
			}
			const int light = _bgLight[idx];
			if (!haveDetail || !light || col != _bgPix[idx]) {
				for (int j = 0; j < O; j++)
					for (int i = 0; i < O; i++)
						_out[o + j * pitch + i] = col;
				continue;
			}
			for (int j = 0; j < O; j++)
				for (int i = 0; i < O; i++) {
					uint32 c = _detail[o + j * pitch + i];
					if (light < 255) {
						byte r, g, b;
						_format.colorToRGB(c, r, g, b);
						c = _format.RGBToColor(r * light / 255, g * light / 255, b * light / 255);
					}
					_out[o + j * pitch + i] = c;
				}
		}
	}
	if (g_verbBar)
		g_verbBar->drawFine(_out.data(), pitch, _format, Common::Rect(hi.left * O, hi.top * O, hi.right * O, hi.bottom * O));
}

void HiResSpriteDriver::compose(const Common::Rect &r) {
	updateDetail();
	for (int y = r.top * S; y < r.bottom * S; y++)
		memset(&_fineSet[y * _screenW + r.left * S], 0, r.width() * S);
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
					for (int i = 0; i < S; i++) {
						d[i] = col;
						_bgLight[d + i - _hires] = 0;
					}
				continue;
			}
			// (in the original art the game's own pixels show, sprites and all)
			if (!_sprites->originalArt() && _sprites->isOwned(x, y, c))
				c = _sprites->underAt(x, y);
			uint32 *d = _hires + (y * S) * _screenW + x * S;
			// the room background where it still shows, from its 4x painting
			if (const byte *bg = _sprites->pictureBlock(x, y, c)) {
				const int bgPitch = _sprites->pictureArtWidth() * 4;
				for (int j = 0; j < S; j++, d += _screenW, bg += bgPitch)
					for (int i = 0; i < S; i++)
					{
						d[i] = _format.RGBToColor(bg[i * 4], bg[i * 4 + 1], bg[i * 4 + 2]);
						_bgPix[d + i - _hires] = d[i];
						_bgLight[d + i - _hires] = 255;
					}
				continue;
			}
			const uint32 col = _pal32[c];
			for (int j = 0; j < S; j++, d += _screenW)
				for (int i = 0; i < S; i++) {
					d[i] = col;
					_bgLight[d + i - _hires] = 0;
				}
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
	for (int16 y = scan.top; y < scan.bottom && !_sprites->originalArt(); y++) {
		for (int16 x = scan.left; x < scan.right; x++) {
			const uint16 id = _sprites->ownerAt(x, y);
			if (id && _sprites->isOwned(x, y, _bmp[y * _lowW + x]) && Common::find(ids.begin(), ids.end(), id) == ids.end())
				ids.push_back(id);
		}
	}
	Common::sort(ids.begin(), ids.end());

	const Common::Rect clipHi(r.left * S, r.top * S, r.right * S, r.bottom * S);
	// 1b. a soft shadow on the ground under each walking character, before any sprite is drawn
	for (uint i = 0; i < ids.size(); i++)
		if (_sprites->record(ids[i]).groundShadow)
			drawGroundShadow(_sprites->record(ids[i]), clipHi);
	for (uint i = 0; i < ids.size(); i++)
		drawRecord(_sprites->record(ids[i]), clipHi);

	// 2b. box text in the clear font, over what the game drew
	drawTextLines(r, clipHi);

	// 3. a soft drop shadow down and right of each window (message boxes, speech bubbles), as deep as the
	// redraw margin round a changed rect, so it comes and goes with its window
	const int sh = HiResSprites::kWindowShadow * S;
	for (uint w = 0; w < _windows.size(); w++) {
		const Common::Rect &win = _windows[w];
		if (win.width() >= _lowW - 2) // the full-screen picture window, not a box
			continue;
		Common::Rect shadowHi(win.left * S + sh, win.top * S + sh, win.right * S + sh, win.bottom * S + sh);
		shadowHi.clip(clipHi);
		shadowHi.clip(Common::Rect(0, 0, _lowW * S, _lowH * S));
		for (int hy = shadowHi.top; hy < shadowHi.bottom; hy++) {
			uint32 *d = _hires + hy * _screenW + shadowHi.left;
			for (int hx = shadowHi.left; hx < shadowHi.right; hx++, d++) {
				if (inWindow(hx / S, hy / S))
					continue;
				// darker near the box, fading out at the shadow's far edges
				const int fromRight = win.right * S + sh - 1 - hx, fromBottom = win.bottom * S + sh - 1 - hy;
				const int edge = MIN<int>(MIN<int>(fromRight, fromBottom), sh);
				const int keep = 255 - (60 + edge * 140 / sh); // 255 = untouched
				darken(d - _hires, keep);
			}
		}
	}
}

const Graphics::Font *HiResSpriteDriver::textFont(int cellH) {
	if (_textFontMissing)
		return nullptr;
	if (_textFonts.contains(cellH))
		return _textFonts[cellH];
	Common::FSNode node{Common::Path(_sprites->dir() + "/ui/text.ttf")};
	Common::SeekableReadStream *stream = node.exists() ? node.createReadStream() : nullptr;
	Graphics::Font *font = stream ? Graphics::loadTTFFont(stream, DisposeAfterUse::YES, cellH, Graphics::kTTFSizeModeCell,
	                                                      0, 0, Graphics::kTTFRenderModeNormal) : nullptr;
	if (!font) {
		debug(1, "HiRes: no %s/ui/text.ttf: box text stays in the game's font", _sprites->dir().c_str());
		_textFontMissing = true;
		return nullptr;
	}
	_textFonts[cellH] = font;
	return font;
}

void HiResSpriteDriver::drawTextLines(const Common::Rect &r, const Common::Rect &clipHi) {
	if (g_textBlocks.empty() || (g_verbBar && g_verbBar->silent()))
		return;
	for (uint i = 0; i < g_textBlocks.size(); i++) {
		TextBlock &block = g_textBlocks[i];
		if (!block.rect.intersects(r))
			continue;
		// only while the screen still shows exactly what the game drew there
		if (hashPixels(block.rect, [this](int16 x, int16 y) { return (uint32)_bmp[y * _lowW + x]; }) != block.hash)
			continue;
		// on a plain background: every pixel the pen or one other colour
		int bg = -1;
		bool plain = true;
		for (int16 y = block.rect.top; y < block.rect.bottom && plain; y++)
			for (int16 x = block.rect.left; x < block.rect.right; x++) {
				const byte c = _bmp[y * _lowW + x];
				if (c == block.pen)
					continue;
				if (bg < 0)
					bg = c;
				else if (c != bg) {
					plain = false;
					break;
				}
			}
		if (!plain || bg < 0)
			continue;

		const Common::Rect hi(block.rect.left * S, block.rect.top * S, block.rect.right * S, block.rect.bottom * S);
		if (!block.cell && !layOut(block, hi.width(), hi.height()))
			return; // no font
		const Graphics::Font *font = textFont(block.cell);

		Common::Rect area = hi;
		area.clip(clipHi);
		if (area.isEmpty())
			continue;
		for (int y = area.top; y < area.bottom; y++) {
			uint32 *d = _hires + y * _screenW + area.left;
			for (int x = area.left; x < area.right; x++)
				*d++ = _pal32[bg];
		}
		Graphics::Surface screen;
		screen.init(_screenW, _screenH, _screenW * 4, _hires, _format);
		Graphics::Surface sub = screen.getSubArea(area);
		const int lineH = font->getFontHeight();
		int y = hi.top + (hi.height() - lineH * (int)block.lines.size()) / 2;
		for (uint l = 0; l < block.lines.size(); l++, y += lineH) {
			const int w = font->getStringWidth(block.lines[l]);
			int x = hi.left;
			if (block.align == 1)
				x = hi.left + (hi.width() - w) / 2;
			else if (block.align == -1)
				x = hi.right - w;
			font->drawString(&sub, block.lines[l], x - area.left, y - area.top, MAX(w, 1) + 8, _pal32[block.pen]);
		}
	}
}

bool HiResSpriteDriver::layOut(TextBlock &block, int w, int h) {
	// the words, and the game's own line breaks
	Common::Array<Common::Array<Common::String> > paragraphs(1);
	Common::String word;
	for (uint i = 0; i <= block.text.size(); i++) {
		const char c = i < block.text.size() ? block.text[i] : '\0';
		if (c == ' ' || c == '\0' || c == '\n' || c == '\r') {
			if (!word.empty())
				paragraphs.back().push_back(word);
			word.clear();
			if (c == '\n' || (c == '\r' && (i + 1 >= block.text.size() || block.text[i + 1] != '\n')))
				paragraphs.push_back(Common::Array<Common::String>());
		} else
			word += c;
	}
	// the biggest font (up to a quarter over the game's line height) whose word-wrapped lines fit the box
	const int base = block.lineH * S;
	for (int cell = base * 5 / 4; cell >= base * 2 / 3; cell -= 2) {
		const Graphics::Font *font = textFont(cell);
		if (!font)
			return false;
		Common::Array<Common::String> lines;
		bool fits = true;
		for (uint p = 0; p < paragraphs.size() && fits; p++) {
			Common::String line;
			for (uint k = 0; k < paragraphs[p].size(); k++) {
				const Common::String next = line.empty() ? paragraphs[p][k] : line + " " + paragraphs[p][k];
				if (line.empty() || font->getStringWidth(next) <= w)
					line = next;
				else {
					lines.push_back(line);
					line = paragraphs[p][k];
				}
				if (font->getStringWidth(line) > w)
					fits = false; // one word wider than the box
			}
			if (!line.empty() || paragraphs.size() > 1)
				lines.push_back(line);
		}
		while (!lines.empty() && lines.back().empty())
			lines.pop_back();
		block.cell = cell;
		block.lines = lines;
		if (fits && font->getFontHeight() * (int)lines.size() <= h)
			break;
	}
	return true;
}

void HiResSpriteDriver::redrawText(const Common::Rect &r) {
	if (hashPixels(r, [this](int16 x, int16 y) { return (uint32)_bmp[y * _lowW + x]; }) ==
	    hashPixels(r, [](int16 x, int16 y) { return (uint32)g_sci->_gfxScreen->getVisual(x, y); }))
		refresh(r);
}

void hiResTextRedraw(const Common::Rect &r) {
	if (g_hiresDriver)
		g_hiresDriver->redrawText(r);
}

void hiResRedrawAll() {
	if (g_hiresDriver)
		g_hiresDriver->redrawAll();
}

void HiResSpriteDriver::drawGroundShadow(const HiResSprites::Record &rec, const Common::Rect &clipHi) {
	// an ellipse round the feet (the cel's bottom row), darkest in the middle and fading out; it stays
	// within the cel's width and the redraw margin below it, so it comes and goes with the character
	const float cx = (rec.rect.left + rec.rect.right) * S * 0.5f;
	const float cy = (rec.rect.bottom - 1) * S + S * 0.5f;
	const float rx = MAX<float>(rec.rect.width() * S * 0.5f + S, S * 2.0f);
	const float ry = MIN<float>(MAX<float>(rx * 0.3f, S * 1.5f), HiResSprites::kMaxSpill * S + S * 0.5f);
	Common::Rect area((int)(cx - rx), (int)(cy - ry), (int)(cx + rx) + 1, (int)(cy + ry) + 1);
	area.clip(clipHi);
	area.clip(Common::Rect(rec.limit.left * S, rec.limit.top * S, rec.limit.right * S, rec.limit.bottom * S));
	area.clip(Common::Rect(0, 0, _lowW * S, _lowH * S));
	if (area.isEmpty())
		return;
	GfxScreen *screen = _sprites->screen();
	for (int hy = area.top; hy < area.bottom; hy++) {
		const int ly = hy / S;
		const float dy = (hy + 0.5f - cy) / ry;
		uint32 *d = _hires + hy * _screenW + area.left;
		for (int hx = area.left; hx < area.right; hx++, d++) {
			const float dx = (hx + 0.5f - cx) / rx;
			const float e = dx * dx + dy * dy;
			if (e >= 1.0f)
				continue;
			const int lx = hx / S;
			if (inWindow(lx, ly))
				continue;
			// something in front of the character hides its shadow too
			if (rec.priority < screen->getPriority(lx, ly))
				continue;
			// a firm middle with a soft rim: up to ~55% darker
			const float f = MIN<float>(1.0f, (1.0f - e) * 2.2f);
			const int keep = 255 - (int)(140.0f * f * (2.0f - f));
			darken(d - _hires, keep);
		}
	}
}

void HiResSpriteDriver::drawRecord(const HiResSprites::Record &rec, const Common::Rect &clipHi) {
	const HiResSprites::Replacement *art = _sprites->artFor(rec);
	if (!art)
		return;
	GfxScreen *screen = _sprites->screen();
	const int celW = rec.rect.width() * S;
	const int celH = rec.rect.height() * S;
	const int x0 = rec.rect.left * S + (celW - art->width) / 2;
	const int y0 = rec.rect.top * S + (celH - art->height) / 2;

	Common::Rect dst(x0, y0, x0 + art->width, y0 + art->height);
	dst.clip(clipHi);
	// where the port cut the low-res cel (the crowd's heads under the status line, room 95)
	dst.clip(Common::Rect(rec.limit.left * S, rec.limit.top * S, rec.limit.right * S, rec.limit.bottom * S));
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
			if (art->fine) { // drawn at the screen's resolution; the composed pixel is the mean
				const int idx = d - _hires;
				uint32 px[O * O];
				finePixels(idx, px);
				int sumR = 0, sumG = 0, sumB = 0;
				for (int k = 0; k < O * O; k++) {
					const byte *f = &art->fine->rgba[(((hy - y0) * O + k / O) * art->fine->width + (hx - x0) * O + k % O) * 4];
					byte r, g, b;
					_format.colorToRGB(px[k], r, g, b);
					float c[3] = { (float)f[0], (float)f[1], (float)f[2] };
					if (tint)
						for (int i = 0; i < 3; i++)
							c[i] = CLIP<float>(tm[i * 4] * f[0] + tm[i * 4 + 1] * f[1] + tm[i * 4 + 2] * f[2] + tm[i * 4 + 3], 0.0f, 255.0f);
					r = ((int)c[0] * f[3] + r * (255 - f[3])) / 255;
					g = ((int)c[1] * f[3] + g * (255 - f[3])) / 255;
					b = ((int)c[2] * f[3] + b * (255 - f[3])) / 255;
					_fineCol[idx * O * O + k] = _format.RGBToColor(r, g, b);
					sumR += r; sumG += g; sumB += b;
				}
				*d = _finePix[idx] = _format.RGBToColor(sumR / (O * O), sumG / (O * O), sumB / (O * O));
				_fineSet[idx] = 1;
				continue;
			}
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
		if (_keys[_nextKey].what.hasPrefix("every=")) {
			// "every=MS/UNTIL/KEY": KEY now and every MS ms up to UNTIL (a long fight without a huge key list)
			const ScriptedKey k = _keys[_nextKey];
			uint ms = 0, until = 0;
			const char *slash = strchr(k.what.c_str() + 6, '/');
			const char *slash2 = slash ? strchr(slash + 1, '/') : nullptr;
			if (slash2 && sscanf(k.what.c_str() + 6, "%u/%u/", &ms, &until) == 2 && ms) {
				_keys[_nextKey].what = Common::String(slash2 + 1); // runs next, as this one
				if (now + ms <= until) {
					ScriptedKey again = { now + ms, k.what };
					uint i = _nextKey + 1;
					while (i < _keys.size() && _keys[i].at <= again.at)
						i++;
					_keys.insert_at(i, again);
				}
			} else
				_nextKey++;
			continue;
		}
		if (_keys[_nextKey].what.hasPrefix("if=")) {
			// "if=COND&COND/KEY": KEY only when every condition holds (a test run reacting like a player):
			// script:NAME (the room's script), cast:NAME (that actor drawn), view:NAME=V (it shows view V),
			// g:N=V / g:N!V (global N is / isn't V)
			const Common::String k = _keys[_nextKey].what;
			const char *slash = strchr(k.c_str() + 3, '/');
			bool ok = slash != nullptr;
			EngineState *s = g_sci->getEngineState();
			SegManager *segMan = s->_segMan;
			Common::String conds = slash ? Common::String(k.c_str() + 3, slash) : Common::String();
			while (ok && !conds.empty()) {
				const char *amp = strchr(conds.c_str(), '&');
				Common::String c = amp ? Common::String(conds.c_str(), amp) : conds;
				conds = amp ? Common::String(amp + 1) : Common::String();
				const bool negate = c.hasPrefix("!"); // "!cond": it must not hold
				if (negate)
					c = Common::String(c.c_str() + 1);
				if (c.hasPrefix("script:")) {
					const reg_t room = s->variables[VAR_GLOBAL][2];
					const int scriptSel = g_sci->getKernel()->findSelector("script");
					const reg_t scr = room.isNull() || scriptSel < 0 ? NULL_REG : readSelector(segMan, room, scriptSel);
					ok = !scr.isNull() && !strcmp(segMan->getObjectName(scr), c.c_str() + 7);
				} else if (c.hasPrefix("cast:") || c.hasPrefix("view:")) {
					Common::String name(c.c_str() + 5);
					int view = -1;
					if (const char *eq = strchr(name.c_str(), '=')) {
						view = atoi(eq + 1);
						name = Common::String(name.c_str(), eq);
					}
					bool found = false;
					if (g_sci->_gfxAnimate) {
						const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
						for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
							if (!it->object.isNull() && (view < 0 || it->viewId == view) &&
							    !strcmp(segMan->getObjectName(it->object), name.c_str()))
								found = true;
					}
					ok = found;
				} else if (c.hasPrefix("g:")) {
					int n = 0, v = 0;
					char op = 0;
					if (sscanf(c.c_str() + 2, "%d%c%d", &n, &op, &v) == 3) {
						const int16 now16 = (int16)s->variables[VAR_GLOBAL][n].getOffset();
						ok = op == '=' ? now16 == v : now16 != v;
					} else
						ok = false;
				} else if (c.hasPrefix("egox>")) {
					// "egox>N": Roger's x is past N (stop the grabber over a spot)
					const reg_t ego = s->variables[VAR_GLOBAL][0];
					ok = !ego.isNull() && (int16)readSelectorValue(segMan, ego, SELECTOR(x)) > atoi(c.c_str() + 5);
				} else
					ok = false;
				if (negate)
					ok = !ok;
			}
			if (ok && slash)
				_keys[_nextKey].what = Common::String(slash + 1); // runs next, as this one
			else
				_nextKey++;
			continue;
		}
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
		else if (what == "kp5") code = Common::KEYCODE_KP5; // SCI's stop (the grabber)
		else if (what.size() >= 2 && what.size() <= 3 && what[0] == 'f' && atoi(what.c_str() + 1) >= 1 && atoi(what.c_str() + 1) <= 12)
			code = (Common::KeyCode)(Common::KEYCODE_F1 + atoi(what.c_str() + 1) - 1);
		else if (what.hasPrefix("text=")) text = Common::String(what.c_str() + 5);
		Common::EventManager *em = g_system->getEventManager();
		int mx, my;
		if (what == "hints" || what == "nohints") {
			// the Alt labels on or off (Alt itself can't be held in a scripted run)
			if (g_verbBar)
				g_verbBar->forceHints(what == "hints");
			_nextKey++;
			continue;
		}
		if (what == "clickego") {
			// test runs: a left click on Roger wherever he is now (a moving Roger can't be hit by time)
			EngineState *s = g_sci->getEngineState();
			const reg_t e = s->variables[VAR_GLOBAL][kGlobalVarEgo];
			SegManager *seg = s->_segMan;
			if (!e.isNull() && lookupSelector(seg, e, SELECTOR(x), nullptr, nullptr) == kSelectorVariable && g_sci->_gfxPorts &&
			    g_sci->_gfxPorts->_picWind) {
				const Port *pic = g_sci->_gfxPorts->_picWind;
				const int x = ((int16)readSelectorValue(seg, e, SELECTOR(x)) + pic->left) * 4 + 2;
				const int y = ((int16)readSelectorValue(seg, e, SELECTOR(y)) + pic->top - 4) * 4 + 2;
				g_system->warpMouse(x * O, y * O);
				Common::Event ev;
				ev.mouse = Common::Point(x * O, y * O);
				ev.type = Common::EVENT_MOUSEMOVE;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONDOWN;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONUP;
				em->pushEvent(ev);
				debug(1, "HiRes: scripted click on Roger at (%d,%d) at %u ms", x, y, now);
			}
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("save=") || what.hasPrefix("load=") || what == "where") {
			// test runs: save / restore a slot (a playthrough goes on from where the last run got to),
			// and log the room and where Roger stands
			if (what == "where") {
				EngineState *s = g_sci->getEngineState();
				const reg_t e = s->variables[VAR_GLOBAL][kGlobalVarEgo];
				SegManager *seg = s->_segMan;
				if (!e.isNull() && lookupSelector(seg, e, SELECTOR(x), nullptr, nullptr) == kSelectorVariable)
					debug(1, "HiRes: where: room %d, ego at (%d,%d) view %d", s->currentRoomNumber(),
					      (int16)readSelectorValue(seg, e, SELECTOR(x)), (int16)readSelectorValue(seg, e, SELECTOR(y)),
					      (int16)readSelectorValue(seg, e, SELECTOR(view)));
				// the room's exits (Room's north/south/east/west properties), for mapping the game
				const reg_t room = s->variables[VAR_GLOBAL][2];
				Common::String exits;
				static const char *const dirs[] = { "north", "south", "east", "west" };
				for (int d = 0; d < 4 && !room.isNull(); d++) {
					const int sel = g_sci->getKernel()->findSelector(dirs[d]);
					if (sel >= 0 && lookupSelector(seg, room, sel, nullptr, nullptr) == kSelectorVariable)
						exits += Common::String::format(" %s=%d", dirs[d], (int16)readSelectorValue(seg, room, sel));
				}
				debug(1, "HiRes: where: exits%s", exits.c_str());
			} else {
				const int slot = atoi(what.c_str() + 5);
				const Common::Error err = what.hasPrefix("save=") ? g_sci->saveGameState(slot, Common::String::format("test %d", slot), false)
				                                                  : g_sci->loadGameState(slot);
				debug(1, "HiRes: scripted %s at %u ms: %s", what.c_str(), now, err.getCode() == Common::kNoError ? "ok" : err.getDesc().c_str());
			}
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("disasm=")) {
			// test runs: every method of a loaded script's objects to the log (finding what a room wants)
			EngineState *s = g_sci->getEngineState();
			const SegmentId seg = s->_segMan->getScriptSegment(atoi(what.c_str() + 7));
			Script *scr = seg ? s->_segMan->getScript(seg) : nullptr;
			if (scr) {
				for (ObjMap::const_iterator it = scr->getObjectMap().begin(); it != scr->getObjectMap().end(); ++it) {
					const Object &obj = it->_value;
					debugN("=== object %s\n", s->_segMan->getObjectName(obj.getPos()));
					for (uint16 m = 0; m < obj.getMethodCount(); m++) {
						reg_t addr = obj.getFunction(m);
						debugN("--- method %s\n", g_sci->getKernel()->getSelectorName(obj.getFuncSelector(m)).c_str());
						reg_t farthest = addr;
						for (int n = 0; n < 4000 && addr.getOffset() > 0; n++) {
							const reg_t prev = addr;
							reg_t jump;
							if (isJumpOpcode(s, addr, jump) && jump > farthest)
								farthest = jump;
							addr = disassemble(s, make_reg32(addr.getSegment(), addr.getOffset()), &obj, false, false, false);
							if (addr.isNull() && prev < farthest)
								addr = prev + 1;
						}
					}
				}
			} else
				debug(1, "HiRes: script %s not loaded", what.c_str() + 7);
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("said=")) {
			// test runs: a Said spec of a loaded script, "said=SCRIPT:HEXOFFSET", to the log as words
			EngineState *s = g_sci->getEngineState();
			const char *colon = strchr(what.c_str() + 5, ':');
			const SegmentId seg = colon ? s->_segMan->getScriptSegment(atoi(what.c_str() + 5)) : 0;
			if (seg) {
				const reg_t at = make_reg(seg, (uint16)strtol(colon + 1, nullptr, 16));
				SegmentRef ref = s->_segMan->dereference(at);
				if (ref.isRaw) {
					debugN("HiRes: said %s: ", what.c_str() + 5);
					g_sci->getVocabulary()->debugDecipherSaidBlock(SciSpan<const byte>(ref.raw, ref.maxSize, "said"));
					debugN("\n");
				}
			}
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("bytes=")) {
			// test runs: raw bytes of a loaded script, "bytes=SCRIPT:HEXOFFSET:COUNT", to the log
			EngineState *s = g_sci->getEngineState();
			int scriptNo = 0;
			uint off = 0, count = 0;
			if (sscanf(what.c_str() + 6, "%d:%x:%u", &scriptNo, &off, &count) == 3) {
				const SegmentId seg = s->_segMan->getScriptSegment(scriptNo);
				Script *scr = seg ? s->_segMan->getScript(seg) : nullptr;
				if (scr) {
					const byte *buf = scr->getBuf();
					Common::String line = Common::String::format("HiRes: bytes %d:%04x:", scriptNo, off);
					for (uint i = 0; i < count && off + i < scr->getBufSize(); i++)
						line += Common::String::format(" %02x", buf[off + i]);
					debug(1, "%s", line.c_str());
				}
			}
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("objs=")) {
			// test runs: every object of a loaded script with its properties (name = value) to the log
			EngineState *s = g_sci->getEngineState();
			const SegmentId seg = s->_segMan->getScriptSegment(atoi(what.c_str() + 5));
			Script *scr = seg ? s->_segMan->getScript(seg) : nullptr;
			if (scr) {
				for (ObjMap::const_iterator it = scr->getObjectMap().begin(); it != scr->getObjectMap().end(); ++it) {
					const Object &obj = it->_value;
					Common::String line = Common::String::format("HiRes: obj %s:", s->_segMan->getObjectName(obj.getPos()));
					const Object *cls = obj.getClass(s->_segMan); // SCI0: the class holds the property names
					for (uint i = 0; i < obj.getVarCount(); i++) {
						const reg_t v = obj.getVariable(i);
						const int sel = cls && i < cls->getVarCount() ? cls->getVarSelector(i) : -1;
						line += Common::String::format(" %s=%s", sel >= 0 ? g_sci->getKernel()->getSelectorName(sel).c_str() : "?",
						                               v.isNumber() ? Common::String::format("%d", (int16)v.getOffset()).c_str() :
						                               s->_segMan->getObjectName(v));
					}
					debug(1, "%s", line.c_str());
				}
			} else
				debug(1, "HiRes: script %s not loaded", what.c_str() + 5);
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("ctlmap=")) {
			// test runs: the live control screen (with what the room added to the picture) in a region,
			// "ctlmap=X0,Y0,X1,Y1" in screen pixels, one hex digit a pixel
			int x0, y0, x1, y1;
			if (sscanf(what.c_str() + 7, "%d,%d,%d,%d", &x0, &y0, &x1, &y1) == 4 && g_sci->_gfxScreen) {
				for (int y = y0; y < y1; y++) {
					Common::String row = Common::String::format("HiRes: ctl %3d ", y);
					for (int x = x0; x < x1; x++)
						row += Common::String::format("%x", g_sci->_gfxScreen->getControl(x, y) & 15);
					debug(1, "%s", row.c_str());
				}
			}
			_nextKey++;
			continue;
		}
		if (what == "things") {
			if (g_verbBar)
				g_verbBar->logThings();
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("gametext=")) {
			// test runs: as if the game had just shown this message (the verb bar's "too far" retry)
			if (g_verbBar)
				g_verbBar->gameText(what.c_str() + 9);
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("verb=")) {
			// test runs: choose a verb as if its button were clicked (walk, look, hand, talk, smell)
			if (g_verbBar)
				g_verbBar->testVerb(Common::String(what.c_str() + 5));
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("item=")) {
			if (g_verbBar)
				g_verbBar->testPickItem(Common::String(what.c_str() + 5));
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("choose=")) {
			// click the "Do what?" row with this text (a test of what the bar offers)
			Common::Point hi;
			if (g_verbBar && g_verbBar->menuRowAt(Common::String(what.c_str() + 7), hi)) {
				Common::Event ev;
				ev.mouse = hi * (int)O;
				ev.type = Common::EVENT_LBUTTONDOWN;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONUP;
				em->pushEvent(ev);
				debug(1, "HiRes: scripted choose '%s' at %u ms", what.c_str() + 7, now);
			}
			_nextKey++;
			continue;
		}
		if (what.hasPrefix("clickon=") && g_sci->_gfxAnimate) {
			// test runs: a left click on the middle of the actor of that object name (one that moves about)
			SegManager *segMan = g_sci->getEngineState()->_segMan;
			const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
			const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
			// "clickon=NAME:N": only when it stands within N pixels (x) of Roger, as a player waits for it
			Common::String name(what.c_str() + 8);
			// "?OBJ=VIEW": only while that actor shows that view (the red robot winding up a punch, 205)
			Common::String ifObj;
			int ifView = -1;
			if (const char *q = strchr(name.c_str(), '?')) {
				const char *eq = strchr(q, '=');
				if (eq) {
					ifObj = Common::String(q + 1, eq);
					ifView = atoi(eq + 1);
				}
				name = Common::String(name.c_str(), q);
			}
			if (ifView >= 0) {
				bool showing = false;
				for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
					if (!it->object.isNull() && it->viewId == ifView && !strcmp(segMan->getObjectName(it->object), ifObj.c_str()))
						showing = true;
				if (!showing) {
					_nextKey++;
					continue;
				}
			}
			int within = -1;
			const char *colon2 = strchr(name.c_str(), ':');
			if (colon2) {
				within = atoi(colon2 + 1);
				name = Common::String(name.c_str(), colon2);
			}
			const reg_t egoObj = g_sci->getEngineState()->variables[VAR_GLOBAL][0];
			int egoX = -10000;
			for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
				if (it->object == egoObj)
					egoX = it->x;
			for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
				if (it->object.isNull() || strcmp(segMan->getObjectName(it->object), name.c_str()))
					continue;
				if (within >= 0 && ABS(it->x - egoX) > within)
					break;
				mx = ((it->celRect.left + it->celRect.right) / 2 + (pic ? pic->left : 0)) * 4;
				my = ((it->celRect.top + it->celRect.bottom) / 2 + (pic ? pic->top : 0)) * 4;
				Common::Event ev;
				ev.mouse = Common::Point(mx * O, my * O);
				ev.type = Common::EVENT_MOUSEMOVE;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONDOWN;
				em->pushEvent(ev);
				ev.type = Common::EVENT_LBUTTONUP;
				em->pushEvent(ev);
				debug(1, "HiRes: scripted click on %s at %d,%d (Roger at x %d)", name.c_str(), mx, my, egoX);
				break;
			}
			_nextKey++;
			continue;
		}
		if ((what.hasPrefix("move=") || what.hasPrefix("click=") || what.hasPrefix("rclick=")) &&
		    sscanf(strchr(what.c_str(), '=') + 1, "%d,%d", &mx, &my) == 2) {
			// mouse in 4x screen coordinates: move there, and click (left or right)
			g_system->warpMouse(mx * O, my * O);
			Common::Event ev;
			ev.type = Common::EVENT_MOUSEMOVE;
			ev.mouse = Common::Point(mx * O, my * O);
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

	if (_video) {
		if (_sprites->pictureSerial() != _videoPicSerial) {
			_videoPicSerial = _sprites->pictureSerial();
			debug(1, "HiRes: video: room picture %u shown at %u ms", _sprites->pictureId(), now);
		}
		// one frame per 1/fps second of play; a slow game cycle repeats the frame so time stays true
		const uint32 due = (uint32)((uint64)now * _videoFps / 1000) + 1;
		if (due > _videoFrames)
			writeVideoFrames(due - _videoFrames);
	}

	if (_quitAt && now >= _quitAt && !_quitSent) {
		_quitSent = true;
		Engine::quitGame();
	}
}

void HiResSpriteDriver::writeVideoFrames(uint32 count) {
	_videoBuf.resize(_screenW * _screenH);
	memcpy(_videoBuf.data(), _hires, _screenW * _screenH * 4);
	// the mouse pointer is the backend's, not in the frame: draw it in
	if (CursorMan.isVisible()) {
		const Common::Point m = g_system->getEventManager()->getMousePos() / (int)O;
		auto plot = [this](int x, int y, byte r, byte g, byte b, byte a) {
			if (x < 0 || y < 0 || x >= _screenW || y >= _screenH || !a)
				return;
			uint32 &d = _videoBuf[y * _screenW + x];
			if (a < 255) {
				byte dr, dg, db;
				_format.colorToRGB(d, dr, dg, db);
				r = (r * a + dr * (255 - a)) / 255;
				g = (g * a + dg * (255 - a)) / 255;
				b = (b * a + db * (255 - a)) / 255;
			}
			d = _format.RGBToColor(r, g, b);
		};
		if (_verbCursor) {
			const VerbBar::Image &img = _verbCursor->img;
			for (int y = 0; y < img.h; y++)
				for (int x = 0; x < img.w; x++) {
					const byte *s = &img.rgba[(y * img.w + x) * 4];
					plot(m.x - _verbCursor->hotX + x, m.y - _verbCursor->hotY + y, s[0], s[1], s[2], s[3]);
				}
		} else if (!_cursor.empty()) {
			for (int y = 0; y < (int)_gameCurH; y++)
				for (int x = 0; x < (int)_gameCurW; x++) {
					const byte c = _cursor[y * _gameCurW + x];
					if (c != (byte)_gameCurKey)
						plot(m.x - _gameCurHotX + x, m.y - _gameCurHotY + y, _pal[c * 3], _pal[c * 3 + 1], _pal[c * 3 + 2], 255);
				}
		}
	}
	for (uint32 i = 0; i < count && _video; i++) {
		if (_audioRate) {
			const uint64 want = (uint64)(_videoFrames + i + 1) * _audioRate / _videoFps;
			const uint n = (uint)(want - _audioFrames);
			_audioBuf.resize(n * 4);
			if (n) {
				static_cast<Audio::MixerImpl *>(g_system->getMixer())->mixExternal(_audioBuf.data(), n * 4);
				_videoAudio.write(_audioBuf.data(), n * 4);
			}
			_audioFrames = want;
		}
		if (!videoPipeWrite(_video, _videoBuf.data(), _screenW * _screenH * 4)) {
			warning("HiRes: the video encoder stopped taking frames");
			videoPipeClose(_video);
			_video = nullptr;
		}
	}
	_videoFrames += count;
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
	// SCI_HIRES_SHOT_FULL: also as shown, at the screen's resolution
	if (envOrNull("SCI_HIRES_SHOT_FULL") &&
	    f.open(Common::Path(Common::String::format("%s/full_%04d.png", _shotDir.c_str(), _shotCount)), true)) {
		Graphics::Surface out;
		out.init(_screenW * O, _screenH * O, _screenW * O * 4, _out.data(), _format);
		Graphics::Surface *rgb = out.convertTo(Graphics::PixelFormat::createFormatRGB24());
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
		Common::Array<byte> big(_gameCurW * O * _gameCurH * O);
		for (uint y = 0; y < _gameCurH * O; y++)
			for (uint x = 0; x < _gameCurW * O; x++)
				big[y * _gameCurW * O + x] = _cursor[(y / O) * _gameCurW + x / O];
		CursorMan.replaceCursor(big.data(), _gameCurW * O, _gameCurH * O, _gameCurHotX * O, _gameCurHotY * O, _gameCurKey);
		CursorMan.replaceCursorPalette(_pal, 0, 256);
		return;
	}
	// the verb cursor, in the screen's own format with a key colour for the see-through pixels
	const VerbBar::Image &img = _verbCursor->img;
	const int bpp = _screenFormat.bytesPerPixel;
	const uint32 key = _screenFormat.RGBToColor(255, 0, 255);
	const int cw = img.w * O, ch = img.h * O;
	_verbCursorPixels.resize(cw * ch * bpp);
	for (int i = 0; i < cw * ch; i++) {
		const byte *s = &img.rgba[((i / cw / O) * img.w + (i % cw) / O) * 4];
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
	CursorMan.replaceCursor(_verbCursorPixels.data(), cw, ch, _verbCursor->hotX * O, _verbCursor->hotY * O, key, &_screenFormat);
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
	Common::Point p = GfxDriver::getMousePos() / (int)O;
	if (g_verbBar && _ready)
		const_cast<HiResSpriteDriver *>(this)->updateVerbBar(p);
	Common::Rect fading;
	if (_ready && _sprites->tintFading(fading))
		const_cast<HiResSpriteDriver *>(this)->refresh(fading); // keep a light change fading in
	return Common::Point(p.x / S, p.y / S);
}

void HiResSpriteDriver::setMousePos(const Common::Point &pos) const {
	g_system->warpMouse(pos.x * S * O, pos.y * S * O);
}

void HiResSpriteDriver::setShakePos(int shakeXOffset, int shakeYOffset) const {
	g_system->setShakePos(shakeXOffset * S * O, shakeYOffset * S * O);
}

void HiResSpriteDriver::clearRect(const Common::Rect &r) const {
	GfxDriver::clearRect(Common::Rect(r.left * S * O, r.top * S * O, r.right * S * O, r.bottom * S * O));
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
