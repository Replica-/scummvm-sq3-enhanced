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

#include "common/scummsys.h"
#include "common/debug.h"
#include "common/events.h"
#include "common/file.h"
#include "common/fs.h"
#include "common/ptr.h"
#include "common/savefile.h"
#include "common/system.h"
#include "graphics/font.h"
#include "graphics/fontman.h"
#include "graphics/surface.h"
#include "image/png.h"

#include "sci/sci.h"
#include "sci/engine/kernel.h"
#include "sci/engine/script.h"
#include "sci/engine/selector.h"
#include "sci/engine/seg_manager.h"
#include "sci/engine/state.h"
#include "sci/engine/vm.h"
#include "sci/graphics/animate.h"
#include "sci/graphics/cache.h"
#include "sci/graphics/palette16.h"
#include "sci/graphics/hires.h"
#include "sci/graphics/ports.h"
#include "sci/graphics/screen.h"
#include "sci/graphics/verbbar.h"
#include "sci/graphics/view.h"
#include "sci/parser/vocabulary.h"

namespace Sci {

VerbBar *g_verbBar = nullptr;
static Common::String s_restoredSave;

static const int kScale = 4;
static const int kBarLowH = 24;     // the bar covers the top 24 rows (96 at 4x)
static const int kShowBelowHi = 40; // the mouse in the status line (top 10 rows) brings it in
static const int kSlotW = 160;
static const int kWellMidY = 37;    // the painted bar: the middle of the item's window (4x)

static bool loadImage(const Common::String &path, VerbBar::Image &out) {
	Common::FSNode node{Common::Path(path)};
	Common::File file;
	if (!node.exists() || !file.open(node))
		return false;
	::Image::PNGDecoder decoder;
	if (!decoder.loadStream(file) || !decoder.getSurface())
		return false;
	const Graphics::PixelFormat rgba = Graphics::PixelFormat::createFormatRGBA32();
	const Graphics::Palette &pal = decoder.getPalette();
	Graphics::Surface *conv = decoder.getSurface()->convertTo(rgba, pal.data(), pal.size());
	if (!conv)
		return false;
	out.w = conv->w;
	out.h = conv->h;
	out.rgba.resize(out.w * out.h * 4);
	for (int y = 0; y < conv->h; y++) {
		const uint32 *row = (const uint32 *)conv->getBasePtr(0, y);
		for (int x = 0; x < conv->w; x++) {
			byte a, r, g, b;
			rgba.colorToARGB(row[x], a, r, g, b);
			byte *d = &out.rgba[(y * out.w + x) * 4];
			d[0] = r; d[1] = g; d[2] = b; d[3] = a;
		}
	}
	conv->free();
	delete conv;
	return true;
}

/** Alpha-blend src onto dst (both RGBA bytes) at (x, y). */
static void blend(VerbBar::Image &dst, const VerbBar::Image &src, int x, int y) {
	for (int j = 0; j < src.h; j++) {
		const int dy = y + j;
		if (dy < 0 || dy >= dst.h)
			continue;
		for (int i = 0; i < src.w; i++) {
			const int dx = x + i;
			if (dx < 0 || dx >= dst.w)
				continue;
			const byte *s = &src.rgba[(j * src.w + i) * 4];
			byte *d = &dst.rgba[(dy * dst.w + dx) * 4];
			const int a = s[3];
			for (int c = 0; c < 3; c++)
				d[c] = (s[c] * a + d[c] * (255 - a)) / 255;
			d[3] = MAX<int>(d[3], a);
		}
	}
}

static void fillRect(VerbBar::Image &img, const Common::Rect &r, byte cr, byte cg, byte cb) {
	for (int y = MAX<int>(0, r.top); y < MIN<int>(img.h, r.bottom); y++)
		for (int x = MAX<int>(0, r.left); x < MIN<int>(img.w, r.right); x++) {
			byte *d = &img.rgba[(y * img.w + x) * 4];
			d[0] = cr; d[1] = cg; d[2] = cb; d[3] = 255;
		}
}

static void frameRect(VerbBar::Image &img, const Common::Rect &r, int t, byte cr, byte cg, byte cb) {
	fillRect(img, Common::Rect(r.left, r.top, r.right, r.top + t), cr, cg, cb);
	fillRect(img, Common::Rect(r.left, r.bottom - t, r.right, r.bottom), cr, cg, cb);
	fillRect(img, Common::Rect(r.left, r.top, r.left + t, r.bottom), cr, cg, cb);
	fillRect(img, Common::Rect(r.right - t, r.top, r.right, r.bottom), cr, cg, cb);
}

/** Draw text centred in r, in the given colour (ScummVM's big GUI font, doubled for the 4x screen). */
static void drawText(VerbBar::Image &img, const Common::String &text, const Common::Rect &r, byte cr, byte cg, byte cb, int k = 2) {
	const Graphics::Font *font = FontMan.getFontByUsage(Graphics::FontManager::kBigGUIFont);
	if (!font || text.empty())
		return;
	const int w = MIN<int>(font->getStringWidth(text), r.width() / k);
	const int h = font->getFontHeight();
	Graphics::Surface s;
	s.create(w, h, Graphics::PixelFormat::createFormatCLUT8());
	memset(s.getPixels(), 0, w * h);
	font->drawString(&s, text, 0, 0, w, 1, Graphics::kTextAlignLeft, 0, true);
	const int x0 = r.left + (r.width() - w * k) / 2, y0 = r.top + (r.height() - h * k) / 2;
	for (int y = 0; y < h; y++)
		for (int x = 0; x < w; x++)
			if (*(const byte *)s.getBasePtr(x, y))
				fillRect(img, Common::Rect(x0 + x * k, y0 + y * k, x0 + x * k + k, y0 + y * k + k), cr, cg, cb);
	s.free();
}

/** Shrink (or grow, keeping hard pixels) img to fit maxW x maxH. */
static VerbBar::Image fitImage(const VerbBar::Image &src, int maxW, int maxH) {
	VerbBar::Image out;
	if (src.empty())
		return out;
	const float k = MIN<float>((float)maxW / src.w, (float)maxH / src.h);
	out.w = MAX<int>(1, (int)(src.w * k));
	out.h = MAX<int>(1, (int)(src.h * k));
	out.rgba.resize(out.w * out.h * 4);
	for (int y = 0; y < out.h; y++) {
		for (int x = 0; x < out.w; x++) {
			// box filter over the source pixels this one covers (premultiplied)
			const int sx0 = x * src.w / out.w, sx1 = MAX<int>(sx0 + 1, (x + 1) * src.w / out.w);
			const int sy0 = y * src.h / out.h, sy1 = MAX<int>(sy0 + 1, (y + 1) * src.h / out.h);
			uint32 acc[4] = {0, 0, 0, 0}, n = 0;
			for (int sy = sy0; sy < sy1; sy++)
				for (int sx = sx0; sx < sx1; sx++) {
					const byte *s = &src.rgba[(sy * src.w + sx) * 4];
					for (int c = 0; c < 3; c++)
						acc[c] += s[c] * s[3];
					acc[3] += s[3];
					n++;
				}
			byte *d = &out.rgba[(y * out.w + x) * 4];
			for (int c = 0; c < 3; c++)
				d[c] = acc[3] ? acc[c] / acc[3] : 0;
			d[3] = acc[3] / n;
		}
	}
	return out;
}

VerbBar *VerbBar::create(const Common::String &hiresDir) {
	VerbBar *bar = new VerbBar();
	if (!bar->load(hiresDir)) {
		delete bar;
		return nullptr;
	}
	if (!s_restoredSave.empty()) // a save restored before the bar existed (-x at start)
		bar->loadKnowledge(s_restoredSave);
	s_restoredSave.clear();
	return bar;
}

void verbBarRestored(const Common::String &saveName) {
	if (g_verbBar)
		g_verbBar->loadKnowledge(saveName);
	else
		s_restoredSave = saveName;
}

VerbBar::~VerbBar() {
	if (g_verbBar == this)
		g_verbBar = nullptr;
}

bool VerbBar::load(const Common::String &dir) {
	_dir = dir;
	const Common::String ui = dir + "/ui/";
	if (!loadImage(ui + "bar.png", _bar) || !loadImage(ui + "bar_down.png", _barDown) || !loadImage(ui + "inv.png", _panelBg))
		return false;
	static const char *const names[] = { "walk", "look", "take", "talk", "smell" };
	for (int v = kWalk; v <= kSmell; v++) {
		loadImage(ui + "cursor_" + names[v] + ".png", _cursors[v].img);
		_cursors[v].hotX = _cursors[v].img.w / 2;
		_cursors[v].hotY = _cursors[v].img.h / 2;
	}
	// inventory window layout
	Common::File f;
	Common::FSNode node{Common::Path(ui + "inv.txt")};
	if (node.exists() && f.open(node)) {
		while (!f.eos()) {
			Common::String line = f.readLine();
			char key[16];
			int a, b, c, d;
			if (sscanf(line.c_str(), "%15s %d %d %d %d", key, &a, &b, &c, &d) == 5) {
				const Common::Rect r(a, b, c + 1, d + 1);
				if (!strcmp(key, "area")) _panelArea = r;
				else if (!strcmp(key, "look")) _panelLook = r;
				else if (!strcmp(key, "ok")) _panelOk = r;
			}
		}
	}
	_barHi = Common::Rect(0, 0, _bar.w, _bar.h);
	_barY = -_bar.h;
	loadFineBar();
	const int px = (320 * kScale - _panelBg.w) / 2, py = (200 * kScale - _panelBg.h) / 2;
	_panelHi = Common::Rect(px, py, px + _panelBg.w, py + _panelBg.h);
	buildBar();
	debug(1, "VerbBar: loaded from %s", ui.c_str());
	return true;
}

bool VerbBar::gameModal() const {
	if (!g_sci->_gfxPorts || !g_sci->_gfxPorts->hasOpenWindows())
		return false;
	// a window left up while the game runs on (Fester's sales talk, a modeless speech bubble) takes no
	// input: only one the game waits in (a message, a dialog: its main loop stops) is modal
	// A window opened since the game last animated is one it waits in until it shows otherwise (a bubble
	// animates on within a frame): so a click right after a message comes up closes it, not a walk
	if (!g_sci->_gfxAnimate || _windowOpenedAt >= g_sci->_gfxAnimate->lastAnimateTime())
		return true;
	return g_system->getMillis() - g_sci->_gfxAnimate->lastAnimateTime() > 300;
}

bool VerbBar::active() const {
	if (_suspended || !g_sci->getEngineState() || gameModal())
		return false;
	// the game's User object: no bar while the game has taken input away (cut scenes)
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	if (!_userLooked) {
		_userObj = segMan->findObjectByName("User");
		_userLooked = true;
	}
	if (!_userObj.isNull() && SELECTOR(canInput) != -1 &&
	    lookupSelector(segMan, _userObj, SELECTOR(canInput), nullptr, nullptr) == kSelectorVariable &&
	    readSelectorValue(segMan, _userObj, SELECTOR(canInput)) == 0)
		return false;
	return true;
}

void VerbBar::markDirty(const Common::Rect &low) {
	if (_dirty.isEmpty())
		_dirty = low;
	else
		_dirty.extend(low);
}

bool VerbBar::takeDirty(Common::Rect &low) {
	if (_dirty.isEmpty())
		return false;
	low = _dirty;
	_dirty = Common::Rect();
	return true;
}

void VerbBar::stopAfterExit() {
	if (_outRoom == 0xffff)
		return;
	const uint32 now = g_system->getMillis();
	EngineState *s = g_sci->getEngineState();
	if (s->currentRoomNumber() == _outRoom) {
		if (now - _outAt > 15000)
			_outRoom = 0xffff; // never left
		return;
	}
	if (!_outNewRoomAt)
		_outNewRoomAt = now;
	if (now - _outNewRoomAt > 3000) {
		_outRoom = 0xffff; // he stands in the new room already
		return;
	}
	const reg_t e = ego();
	SegManager *segMan = s->_segMan;
	if (e.isNull() || lookupSelector(segMan, e, SELECTOR(mover), nullptr, nullptr) != kSelectorVariable ||
	    readSelector(segMan, e, SELECTOR(mover)).isNull())
		return;
	// still walking that way in the new room: the same arrow again stops him at its edge
	static const Common::KeyCode keys[] = { Common::KEYCODE_INVALID, Common::KEYCODE_LEFT,
		Common::KEYCODE_RIGHT, Common::KEYCODE_DOWN, Common::KEYCODE_UP };
	Common::Event ev;
	ev.type = Common::EVENT_KEYDOWN;
	ev.kbd = Common::KeyState(keys[_outDir]);
	g_system->getEventManager()->pushEvent(ev);
	ev.type = Common::EVENT_KEYUP;
	g_system->getEventManager()->pushEvent(ev);
	debug(1, "VerbBar: into room %d, stopping the walk", s->currentRoomNumber());
	_outRoom = 0xffff;
}

void VerbBar::mouseAt(const Common::Point &hi) {
	stopAfterExit();
	watchDoor();
	const bool act = active();
	bool stillWalking = false; // the sentence waits for him to stop (the last step lands him where it counts)
	if (!_pendingType.empty() && act && g_system->getMillis() >= _pendingAt && g_system->getMillis() < _pendingAt + 3000) {
		const reg_t e = ego();
		SegManager *segMan = g_sci->getEngineState()->_segMan;
		stillWalking = !e.isNull() && lookupSelector(segMan, e, SELECTOR(mover), nullptr, nullptr) == kSelectorVariable &&
		               !readSelector(segMan, e, SELECTOR(mover)).isNull();
	}
	if (!_pendingType.empty() && act && g_system->getMillis() >= _pendingAt && !stillWalking) {
		const Common::String s = _pendingType;
		_pendingType.clear();
		faceNow();
		type(s);
	}
	bool show = _barShown;
	if (!act || _panelShown || _menuShown)
		show = false;
	else if (hi.y < kShowBelowHi)
		show = true;
	else if (hi.y >= _barHi.bottom)
		show = false;
	_barShown = show;
	slideBar();
	_overBar = _barShown && _barHi.contains(hi);
	const int hover = _overBar ? hi.x / kSlotW : -1;
	const bool klein = g_hiresSprites && g_hiresSprites->kleinArt() && !_barFineArt[0].empty();
	if (klein != _barKlein || (hover != _barHover && _barKlein)) { // F11: the other set's bar
		_barHover = hover;
		buildBar();
	}
	_barHover = hover;
	// Alt held: labels on what the verbs can name (kept up to date as things move)
	{
		const bool alt = _forceHints || (g_system->getEventManager()->getModifierState() & Common::KBD_ALT) != 0;
		const bool want = alt && act && !_panelShown && !_menuShown;
		if (want != _hintsShown || (want && g_system->getMillis() - _hintsBuilt > 200)) {
			_hintsShown = want;
			if (want)
				buildHints();
			else
				_hints.clear();
			markDirty(Common::Rect(0, 0, 320, 200));
		}
	}
	if (_retryWanted) {
		// the game said he was too far: close its message, then the same action from right by the thing
		if (gameModal()) {
			if (!_retryEnterSent) {
				pushKey(Common::KeyState(Common::KEYCODE_RETURN, Common::ASCII_RETURN));
				_retryEnterSent = true;
			}
		} else if (act) {
			_retryWanted = false;
			_lastActRetried = true;
			_tight = true;
			actThere(_lastActSentence, _lastActLow, _lastActActor, _lastActNoun);
			_tight = false;
		}
	}
	if (act)
		followWalk();
	{
		const uint16 room = g_sci->getEngineState()->currentRoomNumber();
		if (room != _padRoom) {
			buildPad(room);
			markDirty(Common::Rect(0, 0, 320, 200));
		}
		bool pad = !_pad.empty() && !_panelShown && !_menuShown && !gameModal();
		if (pad && !_padEgoViews.empty()) {
			const reg_t e = ego();
			SegManager *segMan = g_sci->getEngineState()->_segMan;
			const int v = !e.isNull() && lookupSelector(segMan, e, SELECTOR(view), nullptr, nullptr) == kSelectorVariable ?
			              (int16)readSelectorValue(segMan, e, SELECTOR(view)) : -1;
			pad = Common::find(_padEgoViews.begin(), _padEgoViews.end(), v) != _padEgoViews.end();
		}
		if (!_pad.empty() && g_hiresSprites && g_hiresSprites->kleinArt() != _padKlein) { // F11: the other set's pad
			drawPad(_padLit);
			markDirty(Common::Rect(0, 0, 320, 200));
		}
		if (_padLit >= 0 && g_system->getMillis() - _padLitAt > 250) { // the pressed button comes back up
			_padLit = -1;
			drawPad(-1);
			markDirty(Common::Rect(_padHi.left / kScale, _padHi.top / kScale, _padHi.right / kScale + 1, _padHi.bottom / kScale + 1));
		}
		if (pad != _padShown) {
			_padShown = pad;
			markDirty(Common::Rect(_padHi.left / kScale, _padHi.top / kScale, _padHi.right / kScale + 1, _padHi.bottom / kScale + 1));
		}
	}
	if (act && g_sci->getEngineState()->currentRoomNumber() != _phrasesRoom) {
		_phrasesRoom = g_sci->getEngineState()->currentRoomNumber();
		readRoomPhrases();
	}
	if (_panelShown && !act && !_suspended) // a dialog came up over the window: let it be
		closeInventory();
}

const VerbBar::Cursor *VerbBar::wantedCursor() const {
	if (!active() || _overBar || _panelShown || _menuShown)
		return nullptr;
	if (_verb == kItem && _current >= 0)
		return _itemCursor.img.empty() ? nullptr : &_itemCursor;
	if (_verb <= kSmell && !_cursors[_verb].img.empty())
		return &_cursors[_verb];
	return nullptr;
}

void VerbBar::loadFineBar() {
	if (!g_hiresSprites)
		return;
	static const char *const names[] = { "bar", "bar_down", "bar_over" };
	const int O = HiResSprites::kOut;
	for (int i = 0; i < 3; i++) {
		const Common::String path = g_hiresSprites->kleinDir() + "/ui/" + names[i] + ".png";
		if (!loadImage(path, _barFineArt[i]) || _barFineArt[i].w != _bar.w * O || _barFineArt[i].h != _bar.h * O) {
			if (!_barFineArt[i].empty())
				warning("VerbBar: %s must be %dx%d, ignored", path.c_str(), _bar.w * O, _bar.h * O);
			_barFineArt[0] = Image();
			return;
		}
	}
}

/** The bar comes down from the top edge and goes back up, in about an eighth of a second. */
void VerbBar::slideBar() {
	const int h = _barHi.height(), target = _barShown ? 0 : -h;
	const uint32 now = g_system->getMillis();
	if (_barY != target) {
		const int step = MAX<int>(1, h * (int)MIN<uint32>(now - _barMoved, 40) / 130);
		_barY = _barY < target ? MIN(target, _barY + step) : MAX(target, _barY - step);
		markDirty(Common::Rect(0, 0, 320, kBarLowH));
	}
	_barMoved = now;
}

void VerbBar::buildBar() {
	_barKlein = g_hiresSprites && g_hiresSprites->kleinArt() && !_barFineArt[0].empty();
	if (_barKlein) {
		const int O = HiResSprites::kOut;
		_barFine = _barFineArt[0];
		for (int slot = 0; slot < kSlotCount; slot++) {
			const int state = slot == (int)_verb ? 1 : slot == _barHover ? 2 : 0;
			const int x = slot * kSlotW * O;
			for (int y = 0; state && y < _barFine.h; y++)
				memcpy(&_barFine.rgba[(y * _barFine.w + x) * 4], &_barFineArt[state].rgba[(y * _barFine.w + x) * 4], kSlotW * O * 4);
		}
		if (!_currentIcon.empty()) { // the current item in its well
			Image big;
			big.w = _currentIcon.w * O;
			big.h = _currentIcon.h * O;
			big.rgba.resize(big.w * big.h * 4);
			for (int y = 0; y < big.h; y++)
				for (int x = 0; x < big.w; x++)
					memcpy(&big.rgba[(y * big.w + x) * 4], &_currentIcon.rgba[((y / O) * _currentIcon.w + x / O) * 4], 4);
			blend(_barFine, big, (kItem * kSlotW + kSlotW / 2) * O - big.w / 2, kWellMidY * O - big.h / 2);
		}
		markDirty(Common::Rect(0, 0, 320, kBarLowH));
		return;
	}
	_barNow = _bar;
	// the selected verb's button shows pressed
	const int slot = (int)_verb;
	for (int y = 0; y < _bar.h; y++)
		memcpy(&_barNow.rgba[(y * _bar.w + slot * kSlotW) * 4], &_barDown.rgba[(y * _bar.w + slot * kSlotW) * 4], kSlotW * 4);
	// the current item in its well
	if (!_currentIcon.empty()) {
		const int cx = kItem * kSlotW + kSlotW / 2, cy = _bar.h / 2 - 2;
		blend(_barNow, _currentIcon, cx - _currentIcon.w / 2, cy - _currentIcon.h / 2);
	}
	markDirty(Common::Rect(0, 0, 320, kBarLowH));
}

void VerbBar::setVerb(Verb v) {
	_verb = v;
	buildBar();
}

reg_t VerbBar::ego() const {
	EngineState *s = g_sci->getEngineState();
	return s->variables[VAR_GLOBAL] ? s->variables[VAR_GLOBAL][0] : NULL_REG;
}

VerbBar::Image VerbBar::iconFor(reg_t item, int maxW, int maxH) const {
	Image img;
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	if (lookupSelector(segMan, item, SELECTOR(view), nullptr, nullptr) != kSelectorVariable)
		return img;
	const int16 view = (int16)readSelectorValue(segMan, item, SELECTOR(view));
	int16 loop = 0, cel = 0;
	if (lookupSelector(segMan, item, SELECTOR(loop), nullptr, nullptr) == kSelectorVariable)
		loop = (int16)readSelectorValue(segMan, item, SELECTOR(loop));
	if (lookupSelector(segMan, item, SELECTOR(cel), nullptr, nullptr) == kSelectorVariable)
		cel = (int16)readSelectorValue(segMan, item, SELECTOR(cel));
	if (view < 0)
		return img;
	// the hi-res replacement when there is one, else the game's cel enlarged
	if (!loadImage(Common::String::format("%s/view_%03d/loop_%02d_cel_%02d.png", _dir.c_str(), view, loop, cel), img)) {
		if (!g_sci->getResMan()->testResource(ResourceId(kResourceTypeView, view)))
			return img;
		GfxView *v = g_sci->_gfxCache->getView(view);
		if (!v)
			return img;
		const int w = v->getWidth(loop, cel), h = v->getHeight(loop, cel);
		const byte clear = v->getCelInfo(loop, cel)->clearKey;
		const SciSpan<const byte> &bmp = v->getBitmap(loop, cel);
		const Palette &pal = g_sci->_gfxPalette16->_sysPalette;
		img.w = w * kScale;
		img.h = h * kScale;
		img.rgba.resize(img.w * img.h * 4);
		for (int y = 0; y < img.h; y++)
			for (int x = 0; x < img.w; x++) {
				const byte c = bmp[(y / kScale) * w + x / kScale];
				byte *d = &img.rgba[(y * img.w + x) * 4];
				d[0] = pal.colors[c].r; d[1] = pal.colors[c].g; d[2] = pal.colors[c].b;
				d[3] = c == clear ? 0 : 255;
			}
	}
	return fitImage(img, maxW, maxH);
}

bool VerbBar::isWord(const Common::String &w) const {
	Vocabulary *voc = g_sci->getVocabulary();
	if (!voc || w.empty())
		return false;
	ResultWordList r;
	voc->lookupWord(r, w.c_str(), w.size());
	return !r.empty();
}

/** "head,droid" -> "head": a box's words, the first being what it is called */
static Common::String firstWord(const Common::String &nouns) {
	const char *comma = strchr(nouns.c_str(), ',');
	return comma ? Common::String(nouns.c_str(), comma) : nouns;
}

Common::String VerbBar::nounFromName(const Common::String &name) const {
	// "Glowing Gem" -> "gem"; try the words from the last one back
	Common::String lower(name);
	lower.toLowercase();
	Common::Array<Common::String> words;
	Common::String cur;
	for (uint i = 0; i <= lower.size(); i++) {
		const char c = i < lower.size() ? lower[i] : ' ';
		if (Common::isAlpha(c)) {
			cur += c;
		} else if (!cur.empty()) {
			words.push_back(cur);
			cur.clear();
		}
	}
	for (int i = (int)words.size() - 1; i >= 0; i--)
		if (isWord(words[i]))
			return words[i];
	return Common::String();
}

Common::String VerbBar::nounAt(const Common::Point &low, reg_t *actor) const {
	*actor = NULL_REG;
	EngineState *s = g_sci->getEngineState();
	SegManager *segMan = s->_segMan;
	// 1. an actor under the cursor (the last one drawn wins: it is in front). Their cel rectangles
	// are in the picture port's own coordinates (below the status line), the click in the screen's.
	if (g_sci->_gfxAnimate) {
		const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
		const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
		const Common::Point at = pic ? Common::Point(low.x - pic->left, low.y - pic->top) : low;
		// on the thing's drawn pixels (a pixel's leeway, for thin things like wires), not just its box
		auto onCel = [&](const AnimateEntry &a) {
			if (!a.celRect.contains(at))
				return false;
			if (!g_sci->getResMan()->testResource(ResourceId(kResourceTypeView, a.viewId)))
				return true;
			GfxView *v = g_sci->_gfxCache->getView(a.viewId);
			const CelInfo *ci = v ? v->getCelInfo(a.loopNo, a.celNo) : nullptr;
			if (!ci || ci->width != a.celRect.width() || ci->height != a.celRect.height())
				return true; // scaled or odd: the box will do
			const SciSpan<const byte> &bmp = v->getBitmap(a.loopNo, a.celNo);
			for (int dy = -1; dy <= 1; dy++)
				for (int dx = -1; dx <= 1; dx++) {
					const int x = at.x - a.celRect.left + dx, y = at.y - a.celRect.top + dy;
					if (x >= 0 && y >= 0 && x < ci->width && y < ci->height && bmp[y * ci->width + x] != ci->clearKey)
						return true;
				}
			return false;
		};
		// a thing with its own stand spot wins over Roger standing at it (on the ladder, by the hole)
		bool onStandBox = false;
		{
			const Common::Array<Box> boxes = roomBoxes(s->currentRoomNumber());
			for (uint i = 0; i < boxes.size(); i++)
				if (boxes[i].overRoger && boxes[i].r.contains(low))
					onStandBox = true;
		}
		// Roger drawn by another actor while his own is hidden (seated at the controls as "pilot"):
		// that actor, where he is, is Roger himself
		bool egoDrawn = false;
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
			if (it->object == ego())
				egoDrawn = true;
		Common::Point egoAt;
		const bool standIn = !egoDrawn && egoPos(egoAt);
		auto isRoger = [&](const AnimateEntry &a) {
			return a.object == ego() ||
			       (standIn && ABS(a.x - egoAt.x) <= 8 && egoAt.y >= a.celRect.top - 4 && egoAt.y <= a.y + 4);
		};
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
			if (!onCel(*it) || it->object.isNull() || (onStandBox && isRoger(*it)))
				continue;
			Common::String noun;
			if (isRoger(*it))
				noun = "self";
			else
				noun = actorNoun(*it);
			if (!noun.empty())
				*actor = it->object;
			debug(1, "VerbBar: actor %s (view %d loop %d cel %d at %d,%d; Roger %s %d,%d) at (%d,%d) -> '%s'",
			      segMan->getObjectName(it->object), it->viewId, it->loopNo, it->celNo, it->x, it->y, egoDrawn ? "drawn" : standIn ? "hidden" : "unknown", egoAt.x, egoAt.y, low.x, low.y, noun.c_str());
			if (!noun.empty()) {
				// keep looking: something drawn later may be in front
				Common::String later;
				reg_t laterObj;
				for (AnimateList::const_iterator jt = it; ++jt != cast.end();) {
					// Roger standing in front of a thing (the ladder he is on) does not hide it
				if (onCel(*jt) && !jt->object.isNull() && jt->object != ego()) {
						laterObj = jt->object;
						later = laterObj == ego() ? Common::String("self") : actorNoun(*jt);
						if (!later.empty()) {
							*actor = laterObj;
							noun = later;
						}
					}
				}
				return noun;
			}
		}
		// Roger himself is often on the move (riding a belt, walking): a click just beside him counts,
		// unless it is on a thing with its own stand spot (he stands right by those: the hole in a wall)
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
			if (it->object != ego())
				continue;
			Common::Rect near = it->celRect;
			near.grow(8);
			if (!onStandBox && near.contains(at)) {
				*actor = it->object;
				debug(1, "VerbBar: beside Roger at (%d,%d) -> 'self'", low.x, low.y);
				return "self";
			}
		}
		// hidden (buried in the debris pile after the chute): a click where he would stand still means him
		Common::Point feet;
		if (!egoDrawn && !onStandBox && !ego().isNull() && egoPos(feet)) {
			const Common::Rect where(feet.x - 16, feet.y - 40, feet.x + 16, feet.y + 8);
			if (where.contains(at)) {
				*actor = ego();
				debug(1, "VerbBar: where hidden Roger is (%d,%d) -> 'self'", low.x, low.y);
				return "self";
			}
		}
	}
	// 2. the room's hotspots
	const uint16 room = s->currentRoomNumber();
	const Common::Array<Box> boxes = roomBoxes(room);
	Common::String best;
	int bestArea = 0x7fffffff;
	for (uint i = 0; i < boxes.size(); i++) {
		// the smallest one is the most specific; scenery (floor, walls, sky ...) only where nothing else is
		const int area = boxes[i].r.width() * boxes[i].r.height() + (isScenery(firstWord(boxes[i].noun)) ? 1000000 : 0);
		if (boxes[i].r.contains(low) && area < bestArea) {
			bestArea = area;
			best = boxes[i].noun;
		}
	}
	if (!best.empty()) {
		debug(1, "VerbBar: room %d hotspot at (%d,%d) -> '%s'", room, low.x, low.y, best.c_str());
		return best;
	}
	debug(1, "VerbBar: nothing named at (%d,%d) in room %d", low.x, low.y, room);
	return Common::String();
}

bool VerbBar::isScenery(const Common::String &noun) {
	static const char *const scenery[] = { "floor", "deck", "ground", "dirt", "sand", "wall", "ceiling", "sky",
		"air", "cloud", "area", "room" };
	for (int k = 0; k < ARRAYSIZE(scenery); k++)
		if (!scumm_stricmp(noun.c_str(), scenery[k]))
			return true;
	return false;
}

Common::String VerbBar::actorNoun(const AnimateEntry &a) const {
	// the room file may name an actor by its object name and loop ("actor lHand 2 hat,buy": what Fester
	// holds up is one hand actor, its loop the thing); else the noun its object name makes
	EngineState *s = g_sci->getEngineState();
	const char *name = s->_segMan->getObjectName(a.object);
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), s->currentRoomNumber()))};
	if (name && node.exists() && f.open(node)) {
		while (!f.eos()) {
			const Common::String line = f.readLine();
			char obj[64], which[16], words[128];
			if (!line.hasPrefix("actor ") || sscanf(line.c_str() + 6, "%63s %15s %127s", obj, which, words) != 3 ||
			    scumm_stricmp(obj, name))
				continue;
			// "LOOP" or "LOOP:CEL" (-1: any)
			int loop = -1, cel = -1;
			if (sscanf(which, "%d:%d", &loop, &cel) < 1)
				continue;
			if ((loop < 0 || loop == a.loopNo) && (cel < 0 || cel == a.celNo))
				return words;
		}
	}
	return nounFromName(name ? name : "");
}

bool VerbBar::goThrough(const Common::Point &low) {
	EngineState *s = g_sci->getEngineState();
	if (!s || !g_sci->_gfxPorts || !g_sci->_gfxPorts->_picWind)
		return false;
	{
		const Common::Array<Box> says = roomBoxes(s->currentRoomNumber(), true);
		for (uint i = 0; i < says.size(); i++) {
			if (!says[i].noun.hasPrefix("say:") || !says[i].r.contains(low))
				continue;
			bool there = false;
			if (says[i].stand.x >= 0) {
				// already there (sat in the booth): the click is on him, not the spot; but with "!" the sentence
				// goes at once (the ladder down from the generator top, room 75, which he stands at the head of)
				Common::Point at;
				there = egoPos(at) && ABS(at.x - says[i].stand.x + _picLeft) <= 6 && ABS(at.y - says[i].stand.y + _picTop) <= 6;
				if (there && !says[i].bang)
					continue;
			}
			Common::String text = says[i].noun.substr(4);
			for (uint c = 0; c < text.size(); c++)
				if (text[c] == '_')
					text.setChar(' ', c);
			// "say:sit @186,151": walk there first (the empty booth at Monolith Burger), then say it
			if (says[i].stand.x >= 0 && !there) {
				_actAfterWalk = text;
				_walkAct = true;
				_walkNear = Common::Rect();
				_walkReplans = 0;
				if (planWalk(says[i].stand)) {
					_walkExit = 0;
					sendWalkClick(Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop));
					return true;
				}
				if (_planStraight) {
					walkStraight(says[i].stand);
					return true;
				}
				_actAfterWalk.clear();
			}
			if (!text.empty()) // "say:" alone with a stand spot only walks there (he sits down at the booth by himself)
				type(text);
			return true;
		}
	}
	if (_verb == kTalk) // talking says a "say:" box's sentence (ordering from the clerk); it goes through nothing
		return false;
	const Common::Array<Box> boxes = roomBoxes(s->currentRoomNumber());
	const Box *b = nullptr;
	for (uint i = 0; i < boxes.size(); i++)
		if (boxes[i].way && boxes[i].r.contains(low) &&
		    (!b || boxes[i].r.width() * boxes[i].r.height() < b->r.width() * b->r.height()))
			b = &boxes[i];
	if (!b)
		return false;
	// nothing smaller under the click (a thing in the doorway) takes it
	for (uint i = 0; i < boxes.size(); i++)
		if (!boxes[i].way && boxes[i].r.contains(low) && !isScenery(firstWord(boxes[i].noun)) &&
		    boxes[i].r.width() * boxes[i].r.height() < b->r.width() * b->r.height())
			return false;
	const Common::Point target = b->stand.x >= 0 ? b->stand : Common::Point((b->r.left + b->r.right) / 2, b->r.bottom - 1);
	_actAfterWalk.clear();
	_walkAct = false;
	_walkNear = Common::Rect();
	_walkReplans = 0;
	debug(1, "VerbBar: through '%s' (way %d)", b->noun.c_str(), b->way);
	// the stand spot is where to go, even beside an edge or the horizon: the way out comes after it
	_planNoExit = true;
	const bool planned = planWalk(target);
	_planNoExit = false;
	if (planned) {
		_walkExit = b->way;
		sendWalkClick(Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop));
	} else if (_planStraight) {
		walkStraight(target);
		_walkExit = b->way;
	} else {
		_walkExit = b->way;
		walkOut();
	}
	return true;
}

bool VerbBar::pressKeyBox(const Common::Point &low) {
	EngineState *s = g_sci->getEngineState();
	if (!s)
		return false;
	const Common::Array<Box> boxes = roomBoxes(s->currentRoomNumber(), true);
	for (uint i = 0; i < boxes.size(); i++) {
		if (!boxes[i].r.contains(low) || !boxes[i].noun.hasPrefix("key:"))
			continue;
		const Common::String key = boxes[i].noun.substr(4);
		Common::KeyState ks;
		if (!keyFor(key, ks))
			continue;
		debug(1, "VerbBar: key box %s", key.c_str());
		pushKey(ks);
		return true;
	}
	return false;
}

void VerbBar::buildPad(uint16 room) {
	// room file "pad Left=key:left Right=key:right Grab=say:use_claw": a row of buttons in the top left
	// corner (below where the bar comes in), each pressing a key or saying a sentence ("_" for spaces)
	_padRoom = room;
	_pad.clear();
	_padEgoViews.clear();
	_padTitle.clear();
	_padPlace = 0;
	_padSize = 1;
	_padNow = Image();
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), room))};
	if (!node.exists() || !f.open(node))
		return;
	while (!f.eos()) {
		Common::String line = f.readLine();
		line.trim();
		if (!line.hasPrefix("pad "))
			continue;
		const char *p = line.c_str() + 4;
		while (*p) {
			while (*p == ' ' || *p == '\t')
				p++;
			const char *end = p;
			while (*end && *end != ' ' && *end != '\t')
				end++;
			const Common::String word(p, end);
			const char *eq = strchr(word.c_str(), '=');
			if (word.hasPrefix("when:view=")) {
				// only while Roger shows that view (seated in the grabber), not when he walks the room
				for (const char *v = word.c_str() + 10; *v; v++) // a list: "22,23"
					if (v == word.c_str() + 10 || v[-1] == ',')
						_padEgoViews.push_back(atoi(v));
			} else if (word == "place:bottom") {
				_padPlace = 1;
			} else if (word == "place:bottomright") {
				_padPlace = 2;
			} else if (word.hasPrefix("size:")) {
				_padSize = (float)atof(word.c_str() + 5);
			} else if (word.hasPrefix("title:")) {
				_padTitle = word.substr(6);
				for (uint c = 0; c < _padTitle.size(); c++)
					if (_padTitle[c] == '_')
						_padTitle.setChar(' ', c);
			} else if (eq) {
				PadButton b;
				b.label = Common::String(word.c_str(), eq);
				b.action = Common::String(eq + 1);
				_pad.push_back(b);
			}
			p = end;
		}
	}
	if (_pad.empty())
		return;
	_padLit = -1;
	drawPad(-1);
	debug(1, "VerbBar: room %d control pad, %d buttons", room, _pad.size());
}

/** A direction or stop button (round, small, with a glyph); anything else is a big red action button. */
static int padGlyph(const Common::String &label) {
	static const char *const names[] = { "left", "right", "up", "down", "stop" };
	for (int i = 0; i < 5; i++)
		if (label.equalsIgnoreCase(names[i]))
			return i;
	return -1;
}

/** Blend a colour over one pixel of img with coverage a (0..1). */
static void blendPx(VerbBar::Image &m, int x, int y, float r, float g, float b, float a) {
	if (x < 0 || y < 0 || x >= m.w || y >= m.h || a <= 0)
		return;
	a = MIN<float>(a, 1.0f);
	byte *d = &m.rgba[(y * m.w + x) * 4];
	const float da = d[3] / 255.0f, oa = a + da * (1 - a);
	const float c[3] = { CLIP<float>(r, 0, 255), CLIP<float>(g, 0, 255), CLIP<float>(b, 0, 255) };
	for (int k = 0; k < 3; k++)
		d[k] = (byte)(oa > 0 ? (c[k] * a + d[k] * da * (1 - a)) / oa : 0);
	d[3] = (byte)(oa * 255);
}

/** How much of pixel (x,y) a w x h rectangle with corners rounded by rad covers. */
static float roundRectCover(float x, float y, float w, float h, float rad) {
	const float cx = CLIP<float>(x + 0.5f, rad, w - rad), cy = CLIP<float>(y + 0.5f, rad, h - rad);
	const float dx = x + 0.5f - cx, dy = y + 0.5f - cy;
	return CLIP<float>(rad + 0.5f - sqrtf(dx * dx + dy * dy), 0, 1);
}

void VerbBar::drawPad(int lit) {
	// a little console: a brushed steel plate with a screw in each corner and a title, the direction
	// buttons (round, with arrows; stop amber) sunk in a dark well, the action buttons big and red, a
	// stamped label under each; the button last clicked drawn pressed in for a moment
	const Graphics::Font *font = FontMan.getFontByUsage(Graphics::FontManager::kBigGUIFont);
	if (_pad.empty() || !font)
		return;
	const int margin = 14, headH = 30, labelH = font->getFontHeight() + 6, shadow = 8, space = 18;
	const int rAct = 42, bezel = 5;
	const int maxR = rAct + bezel;
	// with up or down among them the direction buttons make a cross (a d-pad, stop in the middle, no
	// labels: the arrows say it); otherwise a row, labelled
	bool cross = false;
	for (uint i = 0; i < _pad.size(); i++)
		cross |= padGlyph(_pad[i].label) == 2 || padGlyph(_pad[i].label) == 3;
	const int rDir = cross ? 25 : 30;
	const int cell = 2 * (rDir + bezel) + 6;
	const int top = margin + headH + 8;
	const int rowH = cross ? MAX<int>(3 * cell, 2 * maxR + 6 + labelH) : 2 * maxR + 6 + labelH;
	const int midY = cross ? top + rowH / 2 : top + maxR;
	// where each button goes, left to right; a gap and a divider where directions meet actions
	int x = margin + 14;
	Common::Array<int> dividers;
	Common::Rect well;
	bool crossPlaced = false;
	const int crossX = x;
	for (uint i = 0; i < _pad.size(); i++) {
		const int glyph = padGlyph(_pad[i].label);
		const bool dir = glyph >= 0;
		if (i > 0 && dir != (padGlyph(_pad[i - 1].label) >= 0)) {
			if (cross && !dir && !crossPlaced) {
				x = crossX + 3 * cell + 10 + space;
				crossPlaced = true;
			}
			dividers.push_back(x + 2);
			x += 22;
		}
		const int r = dir ? rDir : rAct;
		_pad[i].radius = r;
		_pad[i].labelled = !(cross && dir);
		if (cross && dir) {
			static const int gx[] = { 0, 2, 1, 1, 1 }, gy[] = { 1, 1, 0, 2, 1 };
			_pad[i].c = Common::Point(crossX + 5 + gx[glyph] * cell + cell / 2, midY + (gy[glyph] - 1) * cell);
			const Common::Rect c(crossX - 5, midY - 3 * cell / 2 - 6, crossX + 3 * cell + 15, midY + 3 * cell / 2 + 6);
			well = c;
			continue;
		}
		const int slot = MAX<int>(2 * (r + bezel), font->getStringWidth(_pad[i].label) + 8);
		// actions next to a cross: centred on it, the label under
		_pad[i].c = Common::Point(x + slot / 2, cross ? midY - (labelH + 6) / 2 : top + maxR);
		if (dir) {
			const Common::Rect c(x - 8, _pad[i].c.y - r - bezel - 10, x + slot + 8, _pad[i].c.y + r + bezel + 10 + labelH);
			if (well.isEmpty())
				well = c;
			else
				well.extend(c);
		}
		x += slot + space;
	}
	if (cross && !crossPlaced)
		x = crossX + 3 * cell + 10 + space;
	const int plateW = x - space + margin + 14;
	const int plateH = top + rowH + margin;
	Image &m = _padNow;
	m.w = plateW + shadow;
	m.h = plateH + shadow;
	m.rgba.resize(m.w * m.h * 4);
	memset(m.rgba.data(), 0, m.rgba.size());
	const float corner = 12;
	// the drop shadow: the plate's shape, soft, down and to the right
	for (int y = 0; y < m.h; y++)
		for (int xx = 0; xx < m.w; xx++) {
			float a = 0;
			for (int s = 0; s < 3; s++)
				a += roundRectCover(xx - shadow + s * 2 - 2, y - shadow + s * 2 - 2, plateW, plateH, corner + 2) / 3;
			blendPx(m, xx, y, 0, 0, 0, a * 0.55f);
		}
	// the plate: steel, lighter at the top, faint brushed streaks, bevelled edges
	for (int y = 0; y < plateH; y++)
		for (int xx = 0; xx < plateW; xx++) {
			const float cov = roundRectCover(xx, y, plateW, plateH, corner);
			if (cov <= 0)
				continue;
			const float t = (float)y / plateH;
			const uint32 h = (uint32)(y * 2654435761u) ^ (uint32)((xx / 7) * 40503u);
			const float streak = ((h >> 13) & 15) - 7.5f;
			float v = 92 - 40 * t + streak * 0.8f;
			const float in = MIN<float>(MIN<float>((float)xx, (float)y), MIN<float>((float)(plateW - 1 - xx), (float)(plateH - 1 - y)));
			if (in < 3)
				v += (xx < plateW / 2 && y < plateH / 2) || (y < 3 && xx < plateW - 3) || (xx < 3 && y < plateH - 3) ? 45 : -35;
			blendPx(m, xx, y, v * 0.92f, v * 0.97f, v * 1.08f, cov);
		}
	// screws in the corners
	const Common::Point screws[4] = { Common::Point(11, 11), Common::Point(plateW - 12, 11),
	                                  Common::Point(11, plateH - 12), Common::Point(plateW - 12, plateH - 12) };
	for (int s = 0; s < 4; s++)
		for (int y = -6; y <= 6; y++)
			for (int xx = -6; xx <= 6; xx++) {
				const float d = sqrtf((float)(xx * xx + y * y));
				const float a = CLIP<float>(5.5f - d, 0, 1);
				if (a <= 0)
					continue;
				float v = 150 - (xx + y) * 7;
				if (ABS(xx - y) <= 0 && d < 4.5f) // the slot, slanted
					v = 40;
				blendPx(m, screws[s].x + xx, screws[s].y + y, v, v, v * 1.05f, a);
			}
	// the title, stamped in amber, with a groove under it
	drawText(m, _padTitle.empty() ? Common::String("CONTROLS") : _padTitle,
	         Common::Rect(margin + 10, margin - 4, plateW - margin - 10, margin + headH - 6), 250, 200, 90, 1);
	for (int xx = margin + 6; xx < plateW - margin - 6; xx++) {
		blendPx(m, xx, margin + headH - 2, 20, 22, 28, 0.8f);
		blendPx(m, xx, margin + headH - 1, 160, 165, 175, 0.5f);
	}
	// the well round the direction buttons: sunk, darker at the top where the lip shades it
	if (!well.isEmpty())
		for (int y = well.top; y < well.bottom; y++)
			for (int xx = well.left; xx < well.right; xx++) {
				const float cov = roundRectCover(xx - well.left, y - well.top, well.width(), well.height(), 14);
				const float t = (float)(y - well.top) / well.height();
				const float v = 18 + 18 * t;
				blendPx(m, xx, y, v, v * 1.05f, v * 1.2f, cov * 0.95f);
				if (cov > 0 && cov < 1)
					blendPx(m, xx, y, 170, 175, 185, 0.35f * (t > 0.5f ? 1 : 0));
			}
	for (uint i = 0; i < dividers.size(); i++)
		for (int y = margin + headH + 10; y < plateH - margin - 4; y++) {
			blendPx(m, dividers[i], y, 22, 24, 30, 0.9f);
			blendPx(m, dividers[i] + 1, y, 165, 170, 180, 0.5f);
		}
	// the buttons
	int action = 0;
	for (uint i = 0; i < _pad.size(); i++) {
		const int glyph = padGlyph(_pad[i].label);
		const bool pressed = (int)i == lit;
		const int R = _pad[i].radius;
		const Common::Point c = _pad[i].c;
		float br, bg, bb; // the cap's colour
		if (glyph == 4) {
			br = 235; bg = 165; bb = 45;
		} else if (glyph >= 0) {
			br = 150; bg = 160; bb = 178;
		} else if (action++ % 2 == 0) { // actions: red, then blue (punch, block)
			br = 215; bg = 38; bb = 32;
		} else {
			br = 40; bg = 100; bb = 215;
		}
		if (pressed) {
			br = MIN<float>(255, br * 1.25f + 20); bg = MIN<float>(255, bg * 1.25f + 20); bb = MIN<float>(255, bb * 1.25f + 20);
		}
		const int capDy = pressed ? 2 : 0;
		for (int y = -R - bezel - 2; y <= R + bezel + 2; y++)
			for (int xx = -R - bezel - 2; xx <= R + bezel + 2; xx++) {
				const float d = sqrtf((float)(xx * xx + y * y));
				// the bezel ring: dark metal, lit on its lower right where the cap shades the top left
				const float ring = CLIP<float>(R + bezel + 0.5f - d, 0, 1);
				if (ring > 0) {
					const float v = 34 + 26 * (xx + y) / (float)(R + bezel);
					blendPx(m, c.x + xx, c.y + y, v, v, v * 1.1f, ring);
				}
				// the cap, shaded as a dome lit from the top left (from below when pressed)
				const float yy = (float)(y - capDy);
				const float dc = sqrtf((float)(xx * xx) + yy * yy);
				const float cap = CLIP<float>(R + 0.5f - dc, 0, 1);
				if (cap <= 0)
					continue;
				const float slope = -(xx * 0.6f + yy) / R;
				float f = 1 + (pressed ? -0.15f : 0.38f) * slope;
				if (dc > R - 3)
					f *= 0.78f; // the cap's rim
				float r = br * f, g = bg * f, b = bb * f;
				// a glint up on the left
				const float gx = xx + R * 0.35f, gy = yy + R * 0.42f;
				const float gd = sqrtf(gx * gx + gy * gy) / (R * 0.38f);
				if (gd < 1 && !pressed) {
					const float s = (1 - gd) * (1 - gd) * 150;
					r += s; g += s; b += s;
				}
				blendPx(m, c.x + xx, c.y + y, r, g, b, cap);
			}
		// the glyph on the cap
		const float gr = glyph == 4 ? 70 : 28, gg = glyph == 4 ? 40 : 30, gb = glyph == 4 ? 10 : 38;
		const float s = R * 0.42f;
		const float cx = c.x, cy = c.y + capDy;
		if (glyph == 4) {
			for (int y = (int)(cy - s * 0.75f); y < (int)(cy + s * 0.75f); y++)
				for (int xx = (int)(cx - s * 0.75f); xx < (int)(cx + s * 0.75f); xx++)
					blendPx(m, xx, y, gr, gg, gb, 0.9f);
		} else if (glyph >= 0) {
			// a triangle pointing the button's way, drawn by sampling 4 points a pixel
			for (int y = (int)(cy - s - 2); y <= (int)(cy + s + 2); y++)
				for (int xx = (int)(cx - s - 2); xx <= (int)(cx + s + 2); xx++) {
					int hits = 0;
					for (int q = 0; q < 4; q++) {
						float u = xx + 0.25f + 0.5f * (q & 1) - cx, v = y + 0.25f + 0.5f * (q >> 1) - cy;
						if (glyph == 1) u = -u;               // right: mirror of left
						if (glyph == 2) { float t = u; u = v; v = t; }        // up
						if (glyph == 3) { float t = u; u = -v; v = t; }       // down
						// left-pointing: tip at -s, base at +s*0.7
						if (u >= -s && u <= s * 0.7f && ABS(v) <= (u + s) * 0.62f)
							hits++;
					}
					if (hits)
						blendPx(m, xx, y, gr, gg, gb, hits / 4.0f * 0.92f);
				}
		}
		// the stamped label under it
		if (_pad[i].labelled) {
			const Common::Rect lr(c.x - R - bezel - 20, c.y + maxR + 2, c.x + R + bezel + 20, c.y + maxR + 2 + labelH);
			drawText(m, _pad[i].label, Common::Rect(lr.left + 1, lr.top + 1, lr.right + 1, lr.bottom + 1), 20, 22, 28, 1);
			drawText(m, _pad[i].label, lr, 225, 228, 235, 1);
		}
		_pad[i].hi = Common::Rect(c.x - R - bezel, c.y - R - bezel, c.x + R + bezel + 1, c.y + R + bezel + 1);
	}
	// "size:0.7": the whole console shrunk (filtered down; the buttons' hit areas with it)
	if (_padSize > 0 && _padSize < 1) {
		const int w0 = m.w, h0 = m.h;
		m = fitImage(m, (int)(w0 * _padSize), (int)(h0 * _padSize));
		for (uint i = 0; i < _pad.size(); i++) {
			Common::Rect &h = _pad[i].hi;
			h = Common::Rect(h.left * m.w / w0, h.top * m.h / h0, h.right * m.w / w0, h.bottom * m.h / h0);
		}
	}
	paintedPad(lit);
	_padHi = Common::Rect(m.w, m.h);
	// top left under the bar; "place:bottom" bottom left, "place:bottomright" bottom right (off the
	// fighting robots, room 120)
	const int left = _padPlace == 2 ? 320 * kScale - m.w - 6 : 12;
	_padHi.moveTo(left, _padPlace ? 200 * kScale - m.h - 6 : kBarLowH * kScale + 12);
	for (uint i = 0; i < _pad.size(); i++)
		_pad[i].hi.translate(_padHi.left, _padHi.top);
}

void VerbBar::paintedPad(int lit) {
	// The klein set may have the pad painted: ui/pad_<title>.png, laid out as drawPad does (at kOut x the
	// size, shadow and all, so the buttons are where they were), and _lit.png with every button pressed
	// in, of which only the lit one shows
	const int O = HiResSprites::kOut;
	_padFine = Image();
	_padKlein = g_hiresSprites && g_hiresSprites->kleinArt();
	if (!_padKlein || _padTitle.empty())
		return;
	Common::String name = _padTitle;
	name.toLowercase();
	for (uint c = 0; c < name.size(); c++)
		if (name[c] == ' ')
			name.setChar('_', c);
	const Common::String base = g_hiresSprites->kleinDir() + "/ui/pad_" + name;
	Image img, down;
	if (!loadImage(base + ".png", img))
		return;
	if (img.w != _padNow.w * O || img.h != _padNow.h * O) {
		warning("VerbBar: %s.png is %dx%d, the pad needs %dx%d", base.c_str(), img.w, img.h, _padNow.w * O, _padNow.h * O);
		return;
	}
	if (lit >= 0 && lit < (int)_pad.size() && loadImage(base + "_lit.png", down) && down.w == img.w && down.h == img.h) {
		const Common::Rect &b = _pad[lit].hi; // (still inside the pad's picture: drawPad moves it to the screen after this)
		for (int y = MAX<int>(0, b.top * O); y < MIN<int>(img.h, b.bottom * O); y++)
			memcpy(&img.rgba[(y * img.w + b.left * O) * 4], &down.rgba[(y * img.w + b.left * O) * 4], b.width() * O * 4);
	}
	// where something lies over the pad the ordinary drawing shows it, at the 4x picture's size
	_padNow = fitImage(img, _padNow.w, _padNow.h);
	_padFine = img;
	debug(1, "VerbBar: painted pad %s.png", base.c_str());
}

bool VerbBar::clickPad(const Common::Point &hi) {
	if (!_padShown || !_padHi.contains(hi))
		return false;
	for (uint i = 0; i < _pad.size(); i++) {
		if (!_pad[i].hi.contains(hi))
			continue;
		const Common::String &a = _pad[i].action;
		debug(1, "VerbBar: pad button %s: %s", _pad[i].label.c_str(), a.c_str());
		_padLit = i; // drawn pressed in for a moment
		_padLitAt = g_system->getMillis();
		drawPad(i);
		markDirty(Common::Rect(_padHi.left / kScale, _padHi.top / kScale, _padHi.right / kScale + 1, _padHi.bottom / kScale + 1));
		Common::KeyState ks;
		if (a.hasPrefix("key:") && keyFor(a.substr(4), ks)) {
			pushKey(ks);
		} else if (a.hasPrefix("say:")) {
			Common::String s = a.substr(4);
			for (uint c = 0; c < s.size(); c++)
				if (s[c] == '_')
					s.setChar(' ', c);
			type(s);
		}
		break;
	}
	return true; // a click on the plate itself does nothing else
}

bool VerbBar::pressKeyActor(const Common::Point &low) {
	// "keyactor OBJ KEY": a hand click on that actor presses KEY (the arena, room 120: on the red robot
	// a punch, J; on his own a block, M). OBJ "ego" is Roger's; the first line whose actor is hit wins.
	EngineState *s = g_sci->getEngineState();
	if (!s || _verb != kTake || !g_sci->_gfxAnimate)
		return false;
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), s->currentRoomNumber()))};
	if (!node.exists() || !f.open(node))
		return false;
	struct Rule { Common::String obj, key; };
	Common::Array<Rule> rules;
	while (!f.eos()) {
		Common::String line = f.readLine();
		line.trim();
		char obj[64], key[16];
		if (line.hasPrefix("keyactor ") && sscanf(line.c_str() + 9, "%63s %15s", obj, key) == 2)
			rules.push_back(Rule{ obj, key });
	}
	if (rules.empty())
		return false;
	const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
	const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
	const Common::Point at = pic ? Common::Point(low.x - pic->left, low.y - pic->top) : low;
	// the robots overlap when they close in: the one whose drawn pixel is under the click, front first
	// (the cast is drawn back to front)
	auto onPixel = [&](const AnimateEntry &a) {
		if (!a.celRect.contains(at))
			return false;
		if (!g_sci->getResMan()->testResource(ResourceId(kResourceTypeView, a.viewId)))
			return true;
		GfxView *v = g_sci->_gfxCache->getView(a.viewId);
		const CelInfo *ci = v ? v->getCelInfo(a.loopNo, a.celNo) : nullptr;
		if (!ci || ci->width != a.celRect.width() || ci->height != a.celRect.height())
			return true;
		const SciSpan<const byte> &bmp = v->getBitmap(a.loopNo, a.celNo);
		return bmp[(at.y - a.celRect.top) * ci->width + (at.x - a.celRect.left)] != ci->clearKey;
	};
	Common::Array<const AnimateEntry *> front;
	for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
		front.insert_at(0, &*it);
	for (int pass = 0; pass < 2; pass++) // drawn pixels first; else the box
		for (uint i = 0; i < front.size(); i++) {
			const AnimateEntry &a = *front[i];
			if (a.object.isNull() || !(pass ? a.celRect.contains(at) : onPixel(a)))
				continue;
			for (uint r = 0; r < rules.size(); r++) {
				const bool hit = rules[r].obj == "ego" ? a.object == ego() :
				                 rules[r].obj == s->_segMan->getObjectName(a.object);
				Common::KeyState ks;
				if (!hit || !keyFor(rules[r].key, ks))
					continue;
				debug(1, "VerbBar: hand on %s: key %s", rules[r].obj.c_str(), rules[r].key.c_str());
				pushKey(ks);
				return true;
			}
		}
	return false;
}

bool VerbBar::keyFor(const Common::String &key, Common::KeyState &ks) {
	if (key == "space")
		ks = Common::KeyState(Common::KEYCODE_SPACE, ' ');
	else if (key == "enter")
		ks = Common::KeyState(Common::KEYCODE_RETURN, Common::ASCII_RETURN);
	else if (key == "left")
		ks = Common::KeyState(Common::KEYCODE_LEFT);
	else if (key == "right")
		ks = Common::KeyState(Common::KEYCODE_RIGHT);
	else if (key == "up")
		ks = Common::KeyState(Common::KEYCODE_UP);
	else if (key == "down")
		ks = Common::KeyState(Common::KEYCODE_DOWN);
	else if (key == "stop") // keypad 5, Num Lock off: the game's "stop" direction
		ks = Common::KeyState(Common::KEYCODE_KP5);
	else if (key.size() >= 2 && (key[0] == 'f' || key[0] == 'F') && Common::isDigit(key[1]))
		ks = Common::KeyState((Common::KeyCode)(Common::KEYCODE_F1 + atoi(key.c_str() + 1) - 1));
	else if (key.size() == 1 && Common::isAlnum(key[0])) {
		const char c = tolower(key[0]);
		ks = Common::KeyState((Common::KeyCode)c, c);
	} else
		return false;
	return true;
}

void VerbBar::pushKey(const Common::KeyState &ks) {
	Common::Event ev;
	ev.type = Common::EVENT_KEYDOWN;
	ev.kbd = ks;
	g_system->getEventManager()->pushEvent(ev);
	ev.type = Common::EVENT_KEYUP;
	g_system->getEventManager()->pushEvent(ev);
}

bool VerbBar::doorClick(const Common::Point &low, bool withItem) {
	EngineState *s = g_sci->getEngineState();
	if (!s)
		return false;
	const uint16 room = s->currentRoomNumber();
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), room))};
	if (!node.exists() || !f.open(node))
		return false;
	while (!f.eos()) {
		Common::String line = f.readLine();
		line.trim();
		// "door ...": a walk click goes through the next open door; "lockeddoor ... WITHOBJ NOUN": an item
		// click stops him at the next door WITHOBJ stands by (the scanner), turned to it, and uses the item there
		const bool locked = line.hasPrefix("lockeddoor ");
		if (!(locked ? withItem : !withItem) || !(locked || line.hasPrefix("door ")))
			continue;
		char obj[64], key[16], unless[64] = "", noun[32] = "";
		int loop, cel, l, t, r, b;
		const char *rest = line.c_str() + (locked ? 11 : 5);
		if (locked ? sscanf(rest, "%63s %d %d %15s %d %d %d %d %63s %31s", obj, &loop, &cel, key, &l, &t, &r, &b, unless, noun) < 10 :
		             sscanf(rest, "%63s %d %d %15s %d %d %d %d unless %63s", obj, &loop, &cel, key, &l, &t, &r, &b, unless) < 8)
			continue;
		const Common::Rect box(l, t, r, b);
		Common::KeyState ks;
		if (!box.contains(low) || !keyFor(key, ks))
			continue;
		Common::Point at;
		bool inPlace = false, open = false; // a door beside him now: step to it; open (the next loop): on through
		if (g_sci->_gfxAnimate) {
			const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
			for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it)
				if (!it->object.isNull() && Common::String(obj) == s->_segMan->getObjectName(it->object)) {
					const int16 l = (int16)readSelectorValue(s->_segMan, it->object, SELECTOR(loop));
					inPlace = l == loop && (int16)readSelectorValue(s->_segMan, it->object, SELECTOR(cel)) == cel;
					open = l == loop + 1;
				}
		}
		if (inPlace && doorLocked(unless, box) != locked)
			inPlace = false;
		_doorSentence.clear();
		if (locked) {
			_doorSentence = nextAction(noun, _currentNoun);
			if (_doorSentence.empty())
				_doorSentence = "use " + _currentNoun;
			if (inPlace) {
				// at it already, turned to it (his base in the box, facing that way): the sentence at once (the
				// face scanner only takes the picture while it scans)
				const int faceLoop = ks.keycode == Common::KEYCODE_RIGHT ? 0 : ks.keycode == Common::KEYCODE_LEFT ? 1 : -1;
				const reg_t e = ego();
				const bool facing = egoPos(at) && box.contains(Common::Point(at.x + _picLeft, at.y + _picTop - 2)) &&
				                    !e.isNull() && (int16)readSelectorValue(s->_segMan, e, SELECTOR(loop)) == faceLoop;
				debug(1, "VerbBar: door %s: the locked one beside him, %s'%s'", obj, facing ? "" : (Common::String(key) + ", then ").c_str(),
				      _doorSentence.c_str());
				_doorRoom = 0xffff;
				if (facing) {
					type(_doorSentence);
					return true;
				}
				pushKey(ks);
				_pendingType = _doorSentence;
				_pendingAt = g_system->getMillis() + 1500;
				return true;
			}
		}
		if (inPlace || (open && egoPos(at) && box.contains(Common::Point(at.x + _picLeft, at.y + _picTop - 2)))) {
			// he is in that doorway already, or the door is beside him: on through
			debug(1, "VerbBar: door %s: %s, %s", obj, inPlace ? "beside him" : "in the doorway", key);
			_doorRoom = 0xffff;
			pushKey(ks);
			return true;
		}
		_doorObj = obj;
		_doorUnless = unless;
		_doorLocked = locked;
		_doorBox = box;
		_doorLoop = loop;
		_doorCel = cel;
		_doorKey = ks;
		_doorRoom = room;
		_doorAt = g_system->getMillis();
		// walking on already (facing away, a mover): leave him be; another arrow up would stop him
		const reg_t e = ego();
		SegManager *segMan = s->_segMan;
		bool walkingOn = false;
		if (!e.isNull() && lookupSelector(segMan, e, SELECTOR(mover), nullptr, nullptr) == kSelectorVariable)
			walkingOn = !readSelector(segMan, e, SELECTOR(mover)).isNull() &&
			            (int16)readSelectorValue(segMan, e, SELECTOR(loop)) == 3;
		if (!walkingOn)
			pushKey(Common::KeyState(Common::KEYCODE_UP));
		debug(1, "VerbBar: door %s: waiting for loop %d cel %d, then %s", obj, loop, cel, key);
		return true;
	}
	return false;
}

void VerbBar::watchDoor() {
	if (_doorRoom == 0xffff)
		return;
	EngineState *s = g_sci->getEngineState();
	if (!s || s->currentRoomNumber() != _doorRoom || g_system->getMillis() - _doorAt > 90000 || !g_sci->_gfxAnimate) {
		_doorRoom = 0xffff;
		return;
	}
	SegManager *segMan = s->_segMan;
	const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
	for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
		if (it->object.isNull() || _doorObj != segMan->getObjectName(it->object))
			continue;
		const int16 loop = (int16)readSelectorValue(segMan, it->object, SELECTOR(loop));
		const int16 cel = (int16)readSelectorValue(segMan, it->object, SELECTOR(cel));
		if (loop == _doorLoop && cel == _doorCel && doorLocked(_doorUnless, _doorBox) == _doorLocked) {
			debug(1, "VerbBar: door %s in place: stepping aside", _doorObj.c_str());
			pushKey(_doorKey);
			if (_doorLocked && !_doorSentence.empty()) {
				// turned to the locked door: the item there, once he has stopped
				_pendingType = _doorSentence;
				_pendingAt = g_system->getMillis() + 1500;
			}
			_doorRoom = 0xffff;
		}
		return;
	}
}

bool VerbBar::doorLocked(const Common::String &unless, const Common::Rect &box) const {
	if (unless.empty() || !g_sci->_gfxAnimate)
		return false;
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
	for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
		if (it->object.isNull() || unless != segMan->getObjectName(it->object))
			continue;
		const Common::Point p((int16)readSelectorValue(segMan, it->object, SELECTOR(x)) + _picLeft,
		                      (int16)readSelectorValue(segMan, it->object, SELECTOR(y)) + _picTop);
		return box.contains(p);
	}
	return false;
}

bool VerbBar::roomFlag(uint16 room, const char *flag) const {
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), room))};
	if (!node.exists() || !f.open(node))
		return false;
	while (!f.eos()) {
		Common::String line = f.readLine();
		line.trim();
		if (line == flag)
			return true;
	}
	return false;
}

Common::Array<VerbBar::Box> VerbBar::roomBoxes(uint16 room, bool keys) const {
	Common::Array<Box> out;
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), room))};
	if (!node.exists() || !f.open(node))
		return out;
	while (!f.eos()) {
		Common::String line = f.readLine();
		int a, b, c, d, sx, sy;
		char word[64];
		if (line.hasPrefix("#") || sscanf(line.c_str(), "%d %d %d %d %63s", &a, &b, &c, &d, word) != 5)
			continue;
		Box box;
		box.r = Common::Rect(a, b, c, d);
		box.noun = word;
		// "key:X" boxes are buttons on a screen worked by the keyboard (the ship's computer): asked for apart
		// "say:exit" boxes type a sentence for a walk or hand click ("_" for spaces): the way out of a
		// first-person view where Roger isn't drawn (Fester's counter)
		if ((box.noun.hasPrefix("key:") || box.noun.hasPrefix("say:")) != keys)
			continue;
		// "@x,y" after the words: where Roger must stand to do things with it (screen pixels)
		const char *at = strchr(line.c_str(), '@');
		if (at && sscanf(at + 1, "%d,%d", &sx, &sy) == 2)
			box.stand = Common::Point(sx, sy);
		// "!" after the words: it wins over Roger at that spot (the claw under the grabber he rides)
		const char *words = line.c_str();
		for (int k = 0; k < 5 && *words; k++) { // past the four numbers and the noun
			while (*words == ' ' || *words == '\t')
				words++;
			while (*words && *words != ' ' && *words != '\t')
				words++;
		}
		box.bang = strchr(words, '!') != nullptr;
		box.overRoger = box.stand.x >= 0 || box.bang;
		// "go=north": a way in that the game takes only while he heads that way (the shop door, room 43)
		if (const char *go = strstr(words, "go=")) {
			static const char *const ways[] = { "", "west", "east", "south", "north" };
			for (int w = 1; w < 5; w++)
				if (!strncmp(go + 3, ways[w], strlen(ways[w])))
					box.way = w;
		}
		// "ego=x,y": there only while Roger stands at that spot (room coordinates, as "where" gives them):
		// the janitor's closet, which room 90's hallway shows only while he is held at its door
		if (const char *eg = strstr(words, "ego=")) {
			int ex, ey;
			Common::Point p;
			if (sscanf(eg + 4, "%d,%d", &ex, &ey) == 2 && (!egoPos(p) || ABS(p.x - ex) > 3 || ABS(p.y - ey) > 3))
				continue;
		}
		out.push_back(box);
	}
	return out;
}

void VerbBar::buildHints() {
	// a small label on each thing the verbs can name: the room's boxes (not the scenery) at their middle,
	// and the named characters and things on screen over their heads; labels that would cover one
	// another are moved down
	_hints.clear();
	_hintsBuilt = g_system->getMillis();
	const Graphics::Font *font = FontMan.getFontByUsage(Graphics::FontManager::kBigGUIFont);
	if (!font)
		return;
	EngineState *s = g_sci->getEngineState();
	struct Want { Common::String text; Common::Point hi; };
	Common::Array<Want> wants;
	const Common::Array<Box> boxes = roomBoxes(s->currentRoomNumber());
	for (uint i = 0; i < boxes.size(); i++) {
		if (isScenery(firstWord(boxes[i].noun)))
			continue;
		bool seen = false; // one label for a thing in several overlapping boxes: on the biggest
		for (uint k = 0; k < boxes.size() && !seen; k++)
			seen = k != i && boxes[k].noun == boxes[i].noun && boxes[k].r.intersects(boxes[i].r) &&
			       boxes[k].r.width() * boxes[k].r.height() > boxes[i].r.width() * boxes[i].r.height();
		if (!seen)
			wants.push_back(Want{firstWord(boxes[i].noun), Common::Point((boxes[i].r.left + boxes[i].r.right) * kScale / 2,
			                                                  (boxes[i].r.top + boxes[i].r.bottom) * kScale / 2)});
	}
	if (g_sci->_gfxAnimate) {
		const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
		const int ox = pic ? pic->left : 0, oy = pic ? pic->top : 0;
		const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
			if (it->object.isNull() || it->object == ego())
				continue;
			const Common::String noun = nounFromName(s->_segMan->getObjectName(it->object));
			if (noun.empty())
				continue;
			wants.push_back(Want{noun, Common::Point((it->celRect.left + it->celRect.right + 2 * ox) * kScale / 2,
			                                         (it->celRect.top + oy) * kScale - 20)});
		}
	}
	const int k = 2, h = font->getFontHeight() * k + 10;
	for (uint i = 0; i < wants.size(); i++) {
		Hint hint;
		Image &m = hint.img;
		m.w = font->getStringWidth(wants[i].text) * k + 20;
		m.h = h;
		m.rgba.resize(m.w * m.h * 4);
		for (int p = 0; p < m.w * m.h; p++) {
			byte *d = &m.rgba[p * 4];
			d[0] = 16; d[1] = 20; d[2] = 28; d[3] = 190;
		}
		frameRect(m, Common::Rect(0, 0, m.w, m.h), 2, 250, 210, 90);
		drawText(m, wants[i].text, Common::Rect(0, 0, m.w, m.h), 255, 240, 200);
		Common::Rect at(m.w, m.h);
		at.moveTo(CLIP<int>(wants[i].hi.x - m.w / 2, 0, 320 * kScale - m.w), CLIP<int>(wants[i].hi.y - m.h / 2, 0, 200 * kScale - m.h));
		for (int tries = 0; tries < 6; tries++) {
			bool overlap = false;
			for (uint j = 0; j < _hints.size() && !overlap; j++)
				overlap = _hints[j].at.intersects(at);
			if (!overlap)
				break;
			at.translate(0, m.h + 4);
		}
		if (at.bottom > 200 * kScale) // pushed off the bottom: drop it
			continue;
		hint.at = at;
		_hints.push_back(hint);
	}
}

bool VerbBar::silent() const {
	if (_silent && g_system->getMillis() - _silentSince > 1000) {
		debug(1, "VerbBar: input line still open after a second; showing the screen again");
		_silent = false;
	}
	return _silent;
}

void VerbBar::logThings() {
	// test runs: every box and named actor a click can name, with a point to click (4x screen)
	EngineState *s = g_sci->getEngineState();
	const Common::Array<Box> boxes = roomBoxes(s->currentRoomNumber());
	for (uint i = 0; i < boxes.size(); i++)
		if (!isScenery(firstWord(boxes[i].noun)))
			debug(1, "VerbBar: thing box '%s' click=%d,%d%s", boxes[i].noun.c_str(), (boxes[i].r.left + boxes[i].r.right) * kScale / 2,
			      (boxes[i].r.top + boxes[i].r.bottom) * kScale / 2, boxes[i].stand.x >= 0 ? " (stand spot)" : "");
	if (!g_sci->_gfxAnimate)
		return;
	const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
	const int ox = pic ? pic->left : 0, oy = pic ? pic->top : 0;
	const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
	for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
		if (it->object.isNull() || it->object == ego())
			continue;
		const Common::String noun = actorNoun(*it);
		if (!noun.empty())
			debug(1, "VerbBar: thing actor '%s' obj %s at %d,%d clickon=%s", noun.c_str(), s->_segMan->getObjectName(it->object),
			      it->x, it->y, s->_segMan->getObjectName(it->object));
	}
}

void VerbBar::gameText(const char *text) {
	if (text && *text) {
		debug(1, "VerbBar: game says '%s'", text);
		// remembered as the word groups in it: what the player has been told he can do
		// (the input line echoes what the player types, so typed sentences count too)
		rememberHeard(Common::String(text));
	}
	// the answer to the action just said, if it means "you're too far away": once, walk right up and retry
	if (!text || !_lastActAt || _lastActRetried || g_system->getMillis() - _lastActAt > 4000)
		return;
	if (_lastActSentence.hasPrefix("look") || _lastActSentence.hasPrefix("smell"))
		return; // "You can't see it from here" is an answer, not a reach problem
	Common::String t(text);
	t.toLowercase();
	static const char *const far[] = { "closer", "close enough", "from here", "can't reach", "cannot reach",
	                                   "out of reach", "within reach", "quite long enough", "not near enough", "too far" };
	for (uint i = 0; i < ARRAYSIZE(far); i++)
		if (t.contains(far[i])) {
			debug(1, "VerbBar: '%s' -> too far ('%s'): walking right up and trying again", _lastActSentence.c_str(), far[i]);
			_retryWanted = true;
			_retryEnterSent = false;
			_lastActAt = 0;
			return;
		}
}

void VerbBar::rememberHeard(const Common::String &t) {
	if (t.size() <= 5 || Common::find(_heardText.begin(), _heardText.end(), t) != _heardText.end())
		return;
	Common::Array<uint16> groups;
	Common::String lower(t);
	lower.toLowercase();
	Common::String w;
	for (uint i = 0; i <= lower.size(); i++) {
		const char c = i < lower.size() ? lower[i] : ' ';
		if (Common::isAlpha(c)) {
			w += c;
			continue;
		}
		if (w.size() > 1) {
			const Common::Array<uint16> g = groupsOf(w);
			for (uint k = 0; k < g.size(); k++)
				if (Common::find(groups.begin(), groups.end(), g[k]) == groups.end())
					groups.push_back(g[k]);
		}
		w.clear();
	}
	_heardText.push_back(t);
	_heard.push_back(groups);
	if (_heard.size() > 1500) {
		_heard.remove_at(0);
		_heardText.remove_at(0);
	}
}

// <save>.verbs: "SQ3V", version 1, then the done sentences and the heard messages, each a count and
// length-prefixed strings. The word groups are worked out again on loading.
static void writeStrings(Common::WriteStream *out, const Common::Array<Common::String> &list) {
	out->writeUint32LE(list.size());
	for (uint i = 0; i < list.size(); i++) {
		out->writeUint32LE(list[i].size());
		out->write(list[i].c_str(), list[i].size());
	}
}

static bool readStrings(Common::SeekableReadStream *in, Common::Array<Common::String> &list) {
	const uint32 n = in->readUint32LE();
	if (in->eos() || n > 100000)
		return false;
	for (uint32 i = 0; i < n; i++) {
		const uint32 len = in->readUint32LE();
		if (in->eos() || len > 4096)
			return false;
		Common::String s;
		for (uint32 k = 0; k < len; k++)
			s += (char)in->readByte();
		if (in->eos())
			return false;
		list.push_back(s);
	}
	return true;
}

void VerbBar::saveKnowledge(const Common::String &saveName) const {
	const Common::String name = saveName + ".verbs";
	Common::OutSaveFile *out = g_sci->getSaveFileManager()->openForSaving(name, false);
	if (!out) {
		warning("VerbBar: can't write %s", name.c_str());
		return;
	}
	out->writeUint32BE(MKTAG('S', 'Q', '3', 'V'));
	out->writeUint32LE(1);
	writeStrings(out, _doneSentences);
	writeStrings(out, _heardText);
	out->finalize();
	debug(1, "VerbBar: knowledge saved to %s: %u sentences done, %u messages heard", name.c_str(),
	      _doneSentences.size(), _heardText.size());
	delete out;
}

void VerbBar::loadKnowledge(const Common::String &saveName) {
	const Common::String name = saveName + ".verbs";
	Common::ScopedPtr<Common::InSaveFile> in(g_sci->getSaveFileManager()->openForLoading(name));
	// a save made before this was kept (or by hand) has none: the player knows only what this run taught him
	if (!in) {
		debug(1, "VerbBar: no %s, knowledge kept as it is", name.c_str());
		return;
	}
	Common::Array<Common::String> done, heard;
	if (in->readUint32BE() != MKTAG('S', 'Q', '3', 'V') || in->readUint32LE() != 1 ||
	    !readStrings(in.get(), done) || !readStrings(in.get(), heard)) {
		warning("VerbBar: %s is damaged, ignored", name.c_str());
		return;
	}
	_doneSentences = done;
	_heardText.clear();
	_heard.clear();
	for (uint i = 0; i < heard.size(); i++)
		rememberHeard(heard[i]);
	debug(1, "VerbBar: knowledge loaded from %s: %u sentences done, %u messages heard", name.c_str(),
	      _doneSentences.size(), _heardText.size());
}

void VerbBar::windowOpened() {
	_windowOpenedAt = g_system->getMillis();
}

void VerbBar::windowClosed() {
	if (_silent && _enterSeen) {
		_silent = false;
		debug(1, "VerbBar: sentence taken after %u ms", g_system->getMillis() - _silentSince);
	}
}

void VerbBar::type(const Common::String &sentence) {
	debug(1, "VerbBar: typing '%s'", sentence.c_str());
	if (Common::find(_doneSentences.begin(), _doneSentences.end(), sentence) == _doneSentences.end())
		_doneSentences.push_back(sentence);
	if (sentence == _lastActSentence)
		_lastActAt = g_system->getMillis(); // the game's answer to it comes next
	_silent = true;
	_enterSeen = false;
	_silentSince = g_system->getMillis();
	Common::EventManager *em = g_system->getEventManager();
	// "clicked again soon after" counts from when the sentence went in, not from the click (he may walk first)
	_repeatTime = g_system->getMillis();
	for (uint i = 0; i < sentence.size(); i++) {
		Common::Event ev;
		ev.type = Common::EVENT_KEYDOWN;
		const char ch = sentence[i];
		ev.kbd = Common::KeyState((Common::KeyCode)(ch >= 'A' && ch <= 'Z' ? ch - 'A' + 'a' : ch), ch);
		em->pushEvent(ev);
		ev.type = Common::EVENT_KEYUP;
		em->pushEvent(ev);
	}
	Common::Event ev;
	ev.type = Common::EVENT_KEYDOWN;
	ev.kbd = Common::KeyState(Common::KEYCODE_RETURN, Common::ASCII_RETURN);
	em->pushEvent(ev);
	ev.type = Common::EVENT_KEYUP;
	em->pushEvent(ev);
}

void VerbBar::actThere(const Common::String &sentence, const Common::Point &low, reg_t actor, const Common::String &noun) {
	// walk Roger to the thing first (its feet for a character or item, else the reachable spot nearest
	// the click), then say the sentence there, so he is in range when the game checks
	_actAfterWalk.clear();
	_walkReplans = 0;
	_lastActSentence = sentence;
	_lastActNoun = noun;
	_lastActLow = low;
	_lastActActor = actor;
	_lastActAt = 0; // set when it is said
	if (!_tight)
		_lastActRetried = false;
	Common::Point at;
	const Port *pic = g_sci->_gfxPorts ? g_sci->_gfxPorts->_picWind : nullptr;
	if (noun.empty() || noun == "self" || !pic || !egoPos(at)) {
		type(sentence);
		return;
	}
	Common::Point target = low;
	Common::Rect near;
	bool standSpot = false;
	_walkStandSpot = false;
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	// a box with a stand spot over the clicked thing says where he must stand, actor or not (left of
	// Arnoid's wreck, room 52: from anywhere else the game says to come at it from another angle); the
	// thing may be any of the box's names (the pole actor in the "anemometer,pole" box, room 69)
	auto named = [&](const Common::String &words) {
		Common::String rest = words;
		while (!rest.empty()) {
			const char *comma = strchr(rest.c_str(), ',');
			const Common::String w = comma ? Common::String(rest.c_str(), comma) : rest;
			if (w == noun)
				return true;
			rest = comma ? Common::String(comma + 1) : Common::String();
		}
		return false;
	};
	{
		const Common::Array<Box> boxes = roomBoxes(g_sci->getEngineState()->currentRoomNumber());
		for (uint i = 0; i < boxes.size(); i++)
			if (boxes[i].stand.x >= 0 && boxes[i].r.contains(low) && named(boxes[i].noun)) {
				target = boxes[i].stand;
				standSpot = true;
				_walkStandSpot = true;
			}
	}
	_faceLoop = -1;
	Common::Point beside;
	if (standSpot) {
		; // there
	} else if (!actor.isNull() && actor != ego() && besideSmall(actor, beside, _faceLoop)) {
		// a small thing (a waste basket): right against it, facing it (ScumSoft's zapper reaches a step)
		target = Common::Point(beside.x + pic->left, beside.y + pic->top);
		standSpot = true;
	} else if (!actor.isNull() && actor != ego() && lookupSelector(segMan, actor, SELECTOR(x), nullptr, nullptr) == kSelectorVariable) {
		target = Common::Point((int16)readSelectorValue(segMan, actor, SELECTOR(x)) + pic->left,
		                       (int16)readSelectorValue(segMan, actor, SELECTOR(y)) + pic->top);
	} else {
		// A thing in the picture: the walk ends on the floor inside its box, nearest the click (or as
		// near the box as he gets). Never at the box's foot as such: that can be a drop (room 7's head).
		const Common::Array<Box> boxes = roomBoxes(g_sci->getEngineState()->currentRoomNumber());
		int bestArea = 0x7fffffff;
		for (uint i = 0; i < boxes.size(); i++) {
			const int area = boxes[i].r.width() * boxes[i].r.height();
			if (boxes[i].r.contains(low) && firstWord(boxes[i].noun) == noun && area < bestArea) {
				bestArea = area;
				near = boxes[i].r;
				near.translate(-pic->left, -pic->top);
				target = low;
				standSpot = boxes[i].stand.x >= 0;
				_walkStandSpot = standSpot;
				if (standSpot) { // the room file says where he must stand
					target = boxes[i].stand;
					near = Common::Rect();
				}
			}
		}
	}
	if (_tight && !standSpot) {
		// the game said he was too far: right to the character's feet, or to the floor nearest the click
		near = Common::Rect();
		standSpot = true;
	}
	const Common::Point local(target.x - pic->left, target.y - pic->top);
	Common::Rect around = near;
	around.grow(4);
	// close enough already: on the stand spot, by the character, or in the thing's box
	const int tx = standSpot ? 2 : 20, ty = standSpot ? 1 : 8;
	if (near.isEmpty() ? ABS(at.x - local.x) <= tx && ABS(at.y - local.y) <= ty : around.contains(at)) {
		faceNow();
		type(sentence); // close enough already
		return;
	}
	_actAfterWalk = sentence;
	_walkAct = true;
	_walkNear = near;
	if (planWalk(target)) {
		_walkExit = 0; // an action never takes him out of the room
		sendWalkClick(Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop));
		debug(1, "VerbBar: walking to '%s' before '%s'", noun.c_str(), sentence.c_str());
		return;
	}
	if (_planStraight) {
		walkStraight(target);
		debug(1, "VerbBar: walking straight to '%s' before '%s'", noun.c_str(), sentence.c_str());
		return;
	}
	_actAfterWalk.clear(); // as near as he gets already
	if (_tight) {
		// the retry after "get closer" can't take him nearer: the game's answer stands (room 29's sign
		// is never readable), no second helping of it
		debug(1, "VerbBar: no nearer to '%s': not trying '%s' again", noun.c_str(), sentence.c_str());
		return;
	}
	type(sentence);
}

bool VerbBar::besideSmall(reg_t actor, Common::Point &spot, int &faceLoop) const {
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	const reg_t e = ego();
	if (e.isNull() || !g_sci->_gfxScreen || !g_sci->_gfxPorts || !g_sci->_gfxPorts->_picWind)
		return false;
	for (int k = 0; k < 2; k++) {
		const reg_t o = k ? e : actor;
		if (lookupSelector(segMan, o, SELECTOR(brLeft), nullptr, nullptr) != kSelectorVariable ||
		    lookupSelector(segMan, o, SELECTOR(x), nullptr, nullptr) != kSelectorVariable)
			return false;
	}
	auto sel = [&](reg_t o, Selector s) { return (int)(int16)readSelectorValue(segMan, o, s); };
	const int bl = sel(actor, SELECTOR(brLeft)), br = sel(actor, SELECTOR(brRight));
	const int bt = sel(actor, SELECTOR(brTop)), bb = sel(actor, SELECTOR(brBottom));
	if (br - bl <= 0 || br - bl > 20 || bb - bt > 20)
		return false; // not a small thing
	const int ex = sel(e, SELECTOR(x)), ey = sel(e, SELECTOR(y));
	const int dxL = ex - sel(e, SELECTOR(brLeft)), dxR = sel(e, SELECTOR(brRight)) - ex;
	const uint16 illegal = lookupSelector(segMan, e, SELECTOR(illegalBits), nullptr, nullptr) == kSelectorVariable ?
	                       readSelectorValue(segMan, e, SELECTOR(illegalBits)) : 0x8000;
	const Port *pic = g_sci->_gfxPorts->_picWind;
	// room for his widest cel there, as planWalk wants (else it stops him somewhere else)
	int halfW = MAX(dxL, dxR);
	if (lookupSelector(segMan, e, SELECTOR(view), nullptr, nullptr) == kSelectorVariable) {
		const GuiResourceId viewId = (GuiResourceId)readSelectorValue(segMan, e, SELECTOR(view));
		if (g_sci->getResMan()->testResource(ResourceId(kResourceTypeView, viewId))) {
			GfxView *v = g_sci->_gfxCache->getView(viewId);
			for (int l = 0; v && l < v->getLoopCount(); l++)
				for (int c = 0; c < v->getCelCount(l); c++)
					halfW = MAX<int>(halfW, (v->getWidth(l, c) + 1) / 2);
		}
	}
	auto legal = [&](int x, int y) { // his base (his widest cel round x, y-1..y+1) on legal ground
		for (int yy = y - 1; yy <= y + 1; yy++)
			for (int xx = x - halfW; xx <= x + halfW; xx++) {
				if (xx < 0 || xx >= 320 - pic->left || yy < 0 || yy >= 200 - pic->top)
					return false;
				if (illegal & (1 << g_sci->_gfxScreen->getControl(xx + pic->left, yy + pic->top)))
					return false;
			}
		return true;
	};
	// left of it facing right (his right edge two pixels short of its left: within a step), right of it
	// facing left (his base across its rows); else above it facing down (his feet just over its top) or
	// below it facing up
	const int nt = lookupSelector(segMan, actor, SELECTOR(nsTop), nullptr, nullptr) == kSelectorVariable ?
	               sel(actor, SELECTOR(nsTop)) : bt;
	const int cy = (bt + bb) / 2, cx = (bl + br) / 2;
	struct Spot { int x, y, loop, extra; };
	const Spot spots[] = { { bl - 2 - dxR, cy, 0, 0 }, { br + 2 + dxL, cy, 1, 0 },
	                       { cx, nt - 2, 2, 30 }, { cx, bb + 2, 3, 30 } };
	static const char *const faces[] = { "right", "left", "down", "up" };
	int best = -1, bestD = 0;
	for (int i = 0; i < ARRAYSIZE(spots); i++) {
		if (!legal(spots[i].x, spots[i].y))
			continue;
		const int d = ABS(ex - spots[i].x) + ABS(ey - spots[i].y) + spots[i].extra;
		if (best < 0 || d < bestD) {
			best = i;
			bestD = d;
		}
	}
	if (best < 0)
		return false;
	spot = Common::Point(spots[best].x, spots[best].y);
	faceLoop = spots[best].loop;
	debug(1, "VerbBar: beside the small thing at %d,%d facing %s", spot.x, spot.y, faces[best]);
	return true;
}

void VerbBar::faceNow() {
	if (_faceLoop < 0)
		return;
	const reg_t e = ego();
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	if (!e.isNull() && lookupSelector(segMan, e, SELECTOR(loop), nullptr, nullptr) == kSelectorVariable) {
		writeSelectorValue(segMan, e, SELECTOR(loop), _faceLoop);
		debug(1, "VerbBar: facing loop %d at %d,%d base %d,%d-%d,%d xStep %d", _faceLoop,
		      (int16)readSelectorValue(segMan, e, SELECTOR(x)), (int16)readSelectorValue(segMan, e, SELECTOR(y)),
		      (int16)readSelectorValue(segMan, e, SELECTOR(brLeft)), (int16)readSelectorValue(segMan, e, SELECTOR(brTop)),
		      (int16)readSelectorValue(segMan, e, SELECTOR(brRight)), (int16)readSelectorValue(segMan, e, SELECTOR(brBottom)),
		      (int16)readSelectorValue(segMan, e, SELECTOR(xStep)));
		Common::String order;
		const reg_t castObj = g_sci->getEngineState()->variables[VAR_GLOBAL][kGlobalVarCast];
		List *list = castObj.isNull() ? nullptr : segMan->lookupList(readSelector(segMan, castObj, SELECTOR(elements)));
		for (reg_t n = list ? list->first : NULL_REG; !n.isNull();) {
			Node *node = segMan->lookupNode(n);
			if (!node)
				break;
			order += Common::String(" ") + segMan->getObjectName(node->value);
			n = node->succ;
		}
		debug(1, "VerbBar: cast:%s", order.c_str());
	}
	_faceLoop = -1;
}

void VerbBar::walkStraight(const Common::Point &screenTarget) {
	// the game's own straight walk, watched like a planned one (so an action follows it)
	const Port *pic = g_sci->_gfxPorts->_picWind;
	_walk.clear();
	_walk.push_back(Common::Point(screenTarget.x - pic->left, screenTarget.y - pic->top));
	_walkLeg = 0;
	_walkExit = 0;
	_walkRoom = g_sci->getEngineState()->currentRoomNumber();
	_picLeft = pic->left;
	_picTop = pic->top;
	egoPos(_walkLastPos);
	_walkLastMove = g_system->getMillis();
	sendWalkClick(screenTarget);
}

void VerbBar::finishWalk(bool arrived) {
	// the walk is over (there, or as near as he got): the action it was for
	_walk.clear();
	if (!_actAfterWalk.empty()) {
		const Common::String s = _actAfterWalk;
		_actAfterWalk.clear();
		debug(1, "VerbBar: %s, now '%s'", arrived ? "there" : "as near as he gets", s.c_str());
		// a moment later, and only while the game takes input: arriving can start a short scene of its own
		// (at Monolith Burger's booth the game takes the keys away for a beat, and "sit" came out as "t")
		_pendingType = s;
		_pendingAt = g_system->getMillis() + 300;
	}
}

void VerbBar::clickRoom(const Common::Point &low) {
	reg_t actor;
	const Common::String nouns = nounAt(low, &actor);
	const Common::String noun = firstWord(nouns);
	Common::String text;
	switch (_verb) {
	case kLook:  text = noun.empty() ? "look" : "look at " + noun; break;
	case kTake: {
		// the hand does the thing the room's scripts understand for that thing (going in, climbing,
		// opening, getting ...), once he has walked there; "get <thing>" when they know nothing
		Common::String best = nextAction(nouns, Common::String());
		if (best.empty() && isScenery(noun)) {
			// nothing to do with a wall or the floor: the hand just walks there
			planWalk(low);
			return;
		}
		if (best.empty())
			best = noun.empty() || noun == "self" ? Common::String("get") : "get " + noun;
		if (offerChoices(nouns, Common::String(), best, low, actor, noun))
			return;
		actThere(best, low, actor, noun);
		return;
	}
	case kTalk:
		// to a character: walk over first ("If you walk over to the clerk, you won't have to shout")
		if (!noun.empty() && noun != "self" && !actor.isNull()) {
			actThere("talk to " + noun, low, actor, noun);
			return;
		}
		text = noun.empty() ? "talk" : "talk to " + noun;
		break;
	case kSmell: text = noun.empty() ? "smell" : "smell " + noun; break;
	case kItem: {
		if (_currentNoun.empty())
			return;
		// the one sentence the room (and the game) understands with this item and the clicked
		// thing; else a plain "use"/"give" sentence, so the game answers
		Common::String best = nextAction(nouns, _currentNoun);
		if (best.empty()) {
			best = "use " + _currentNoun;
			if (!noun.empty() && noun != "self")
				best = !actor.isNull() ? "give " + _currentNoun + " to " + noun : "use " + _currentNoun + " on " + noun;
		}
		if (offerChoices(nouns, _currentNoun, best, low, actor, noun))
			return;
		actThere(best, low, actor, noun);
		return;
	}
	default:
		return;
	}
	type(text);
}

void VerbBar::clickBar(const Common::Point &hi) {
	const int slot = hi.x / kSlotW;
	switch (slot) {
	case kWalk: case kLook: case kTake: case kTalk: case kSmell:
		setVerb((Verb)slot);
		break;
	case kItem:
		if (_current >= 0)
			setVerb(kItem);
		break;
	case kInventory:
		openInventory();
		break;
	case kOptions: {
		// the game's own menu (Esc), as SQ4's control panel
		Common::Event ev;
		ev.type = Common::EVENT_KEYDOWN;
		ev.kbd = Common::KeyState(Common::KEYCODE_ESCAPE, Common::ASCII_ESCAPE);
		g_system->getEventManager()->pushEvent(ev);
		ev.type = Common::EVENT_KEYUP;
		g_system->getEventManager()->pushEvent(ev);
		break;
	}
	default:
		break;
	}
}

void VerbBar::openInventory() {
	EngineState *s = g_sci->getEngineState();
	SegManager *segMan = s->_segMan;
	_items.clear();
	_picked = -1;
	// every inventory item object (instances of the InvItem class) that Roger owns
	const reg_t owner = ego();
	Common::Array<reg_t> all;
	static const char *const classes[] = { "InvItem", "InvI", "Item" };
	for (int c = 0; c < ARRAYSIZE(classes) && all.empty(); c++)
		all = segMan->findObjectsBySuperClass(classes[c]);
	for (uint i = 0; i < all.size(); i++) {
		const reg_t item = all[i];
		if (lookupSelector(segMan, item, SELECTOR(owner), nullptr, nullptr) != kSelectorVariable)
			continue;
		if (readSelector(segMan, item, SELECTOR(owner)) != owner)
			continue;
		Item it;
		it.obj = item;
		it.name = segMan->getObjectName(item);
		it.noun = nounFromName(it.name);
		it.icon = iconFor(item, 156, 112);
		debug(1, "VerbBar: carrying '%s' (noun '%s')", it.name.c_str(), it.noun.c_str());
		_items.push_back(it);
	}
	debug(1, "VerbBar: %d item objects, %d carried", all.size(), _items.size());
	if (all.empty()) { // no item objects we can read: let the game show its own list
		type("inventory");
		return;
	}
	_panelShown = true;
	_barShown = false;
	buildPanel();
	markDirty(Common::Rect(0, 0, 320, 200));
}

void VerbBar::testVerb(const Common::String &name) {
	static const char *const names[] = { "walk", "look", "hand", "talk", "smell" };
	for (int v = 0; v < ARRAYSIZE(names); v++)
		if (name == names[v]) {
			setVerb((Verb)v);
			debug(1, "VerbBar: test verb %s", names[v]);
			return;
		}
	debug(1, "VerbBar: test verb '%s' unknown", name.c_str());
}

bool VerbBar::testPickItem(const Common::String &noun) {
	// test runs: open the bag, pick the item with this noun (or object name) and press OK
	openInventory();
	for (uint i = 0; i < _items.size(); i++) {
		if (_items[i].noun.equalsIgnoreCase(noun) || _items[i].name.equalsIgnoreCase(noun)) {
			_picked = i;
			clickPanel(Common::Point(_panelHi.left + _panelOk.left + 1, _panelHi.top + _panelOk.top + 1));
			debug(1, "VerbBar: test picked item '%s'", _items[i].name.c_str());
			return true;
		}
	}
	closeInventory();
	debug(1, "VerbBar: test item '%s' not carried", noun.c_str());
	for (uint i = 0; i < _items.size(); i++)
		debug(1, "VerbBar:   carried '%s' (noun '%s')", _items[i].name.c_str(), _items[i].noun.c_str());
	return false;
}

void VerbBar::closeInventory() {
	_panelShown = false;
	markDirty(Common::Rect(_panelHi.left / kScale, _panelHi.top / kScale, (_panelHi.right + kScale - 1) / kScale,
	                       (_panelHi.bottom + kScale - 1) / kScale));
}

void VerbBar::buildPanel() {
	_panelNow = _panelBg;
	const int cw = 172, ch = 164, pad = 8;
	const int cols = MAX<int>(1, (_panelArea.width() - pad) / (cw + pad));
	if (_items.empty())
		drawText(_panelNow, "You aren't carrying anything.", _panelArea, 220, 220, 220);
	for (uint i = 0; i < _items.size(); i++) {
		Item &it = _items[i];
		const int x = _panelArea.left + pad + (i % cols) * (cw + pad);
		const int y = _panelArea.top + pad + (i / cols) * (ch + pad);
		it.cellHi = Common::Rect(x, y, x + cw, y + ch);
		if ((int)i == _picked)
			frameRect(_panelNow, it.cellHi, 3, 255, 220, 80);
		else if ((int)i == _current)
			frameRect(_panelNow, it.cellHi, 2, 120, 120, 120);
		if (!it.icon.empty())
			blend(_panelNow, it.icon, x + (cw - it.icon.w) / 2, y + 8 + (112 - it.icon.h) / 2);
		drawText(_panelNow, it.name, Common::Rect(x + 2, y + 124, x + cw - 2, y + ch - 4), 235, 235, 235);
	}
	markDirty(Common::Rect(_panelHi.left / kScale, _panelHi.top / kScale, _panelHi.right / kScale + 1, _panelHi.bottom / kScale + 1));
}

void VerbBar::clickPanel(const Common::Point &hi) {
	if (!_panelHi.contains(hi)) {
		closeInventory();
		return;
	}
	const Common::Point p(hi.x - _panelHi.left, hi.y - _panelHi.top);
	if (_panelOk.contains(p)) {
		if (_picked >= 0) {
			_current = _picked;
			_currentObj = _items[_current].obj;
			_currentNoun = _items[_current].noun;
			_currentIcon = fitImage(_items[_current].icon, 112, 60);
			_itemCursor.img = fitImage(_items[_current].icon, 64, 64);
			_itemCursor.hotX = _itemCursor.img.w / 2;
			_itemCursor.hotY = _itemCursor.img.h / 2;
			setVerb(kItem);
		}
		closeInventory();
		return;
	}
	if (_panelLook.contains(p)) {
		if (_picked >= 0 && !_items[_picked].noun.empty()) {
			closeInventory();
			type("look at " + _items[_picked].noun);
		}
		return;
	}
	for (uint i = 0; i < _items.size(); i++) {
		if (_items[i].cellHi.contains(p)) {
			_picked = i;
			buildPanel();
			return;
		}
	}
}

// --- Said patterns -> sentences ------------------------------------------------
// A Said pattern is a byte string: word groups (2 bytes, < 0xf0) and operators
// , & / ( ) [ ] # < > (0xf0..0xf9), ended by 0xff. "/" separates verb, direct
// object and indirect object; "," separates alternatives; "( )" groups; "[ ]"
// marks an optional part; "<" attaches a modifier ("look<in/box").

namespace {
struct SaidTok {
	bool word;
	uint16 v;
};

int saidClose(const Common::Array<SaidTok> &t, int i) {
	int depth = 0;
	for (; i < (int)t.size(); i++) {
		if (t[i].word)
			continue;
		if (t[i].v == 0xf3 || t[i].v == 0xf5)
			depth++;
		else if (t[i].v == 0xf4 || t[i].v == 0xf6) {
			if (--depth == 0)
				return i;
		}
	}
	return (int)t.size() - 1;
}

/** Split [b, e) at operator op on depth 0. */
Common::Array<Common::Array<SaidTok> > saidSplit(const Common::Array<SaidTok> &t, int b, int e, uint16 op) {
	Common::Array<Common::Array<SaidTok> > out(1);
	for (int i = b; i < e; i++) {
		if (!t[i].word && (t[i].v == 0xf3 || t[i].v == 0xf5)) {
			const int c = saidClose(t, i);
			for (int k = i; k <= c && k < e; k++)
				out.back().push_back(t[k]);
			i = c;
			continue;
		}
		if (!t[i].word && t[i].v == op) {
			out.push_back(Common::Array<SaidTok>());
			continue;
		}
		out.back().push_back(t[i]);
	}
	return out;
}

static const char *const kCommonWords[] = {
	"look", "get", "take", "put", "open", "close", "push", "pull", "press", "climb", "use", "give", "talk",
	"wear", "remove", "turn", "on", "off", "in", "into", "out", "up", "down", "at", "with", "to", "enter",
	"exit", "leave", "go", "sit", "stand", "eat", "drink", "buy", "sell", "insert", "throw", "drop", "read",
	"search", "move", "jump", "kill", "shoot", "hit", "smell", "listen", "wait", "type", "play", "fix",
	"repair", "start", "stop", "fly", "land", "launch", "board", "unlock", "lock", "cut", "fill", "empty", "install"
};

/** How common a word group's plainest word is (lower is more common; large when none is). */
int commonRank(uint16 group) {
	Common::Array<Common::String> words;
	g_sci->getVocabulary()->getWordsInGroup(group, words);
	for (int c = 0; c < ARRAYSIZE(kCommonWords); c++)
		for (uint i = 0; i < words.size(); i++)
			if (words[i] == kCommonWords[c])
				return c;
	return 1000;
}

/** The plainest word of a word group: a common verb or preposition when the group has one, else the shortest. */
Common::String plainWord(uint16 group) {
	static const char *const common[] = {
		"look", "get", "take", "put", "open", "close", "push", "pull", "press", "climb", "use", "give", "talk",
		"wear", "remove", "turn", "on", "off", "in", "into", "out", "up", "down", "at", "with", "to", "enter",
		"exit", "leave", "go", "sit", "stand", "eat", "drink", "buy", "sell", "insert", "throw", "drop", "read",
		"search", "move", "jump", "kill", "shoot", "hit", "smell", "listen", "wait", "type", "play", "fix",
		"repair", "start", "stop", "fly", "land", "launch", "board", "unlock", "lock", "cut", "fill", "empty"
	};
	Common::Array<Common::String> words;
	g_sci->getVocabulary()->getWordsInGroup(group, words);
	if (words.empty())
		return Common::String();
	for (int c = 0; c < ARRAYSIZE(common); c++)
		for (uint i = 0; i < words.size(); i++)
			if (words[i] == common[c])
				return words[i];
	Common::String best = words[0];
	for (uint i = 1; i < words.size(); i++)
		if (words[i].size() < best.size() || (words[i].size() == best.size() && words[i] < best))
			best = words[i];
	return best;
}

/** The words of the first alternative of a token run (groups collected into groups). */
Common::String saidFirst(const Common::Array<SaidTok> &t, Common::Array<uint16> *groups, uint16 *head) {
	Common::Array<Common::Array<SaidTok> > alts = saidSplit(t, 0, t.size(), 0xf0);
	// every alternative's words are acceptable objects
	if (groups) {
		for (uint a = 0; a < alts.size(); a++)
			for (uint i = 0; i < alts[a].size(); i++)
				if (alts[a][i].word)
					groups->push_back(alts[a][i].v);
	}
	Common::String s;
	// the alternative that starts with the most common word ("climb" over "descend")
	uint pick = 0;
	int pickRank = 100000;
	for (uint a = 0; a < alts.size(); a++) {
		for (uint i = 0; i < alts[a].size(); i++) {
			if (!alts[a][i].word)
				continue;
			const int r = commonRank(alts[a][i].v);
			if (r < pickRank) {
				pickRank = r;
				pick = a;
			}
			break;
		}
	}
	const Common::Array<SaidTok> &first = alts[pick];
	for (uint i = 0; i < first.size(); i++) {
		const SaidTok &k = first[i];
		if (k.word) {
			const Common::String w = plainWord(k.v);
			if (!w.empty()) {
				if (!s.empty())
					s += ' ';
				s += w;
				if (head && !*head)
					*head = k.v;
			}
		} else if (k.v == 0xf3 || k.v == 0xf5) {
			const int c = saidClose(first, i);
			const bool optional = k.v == 0xf5;
			Common::Array<SaidTok> inner;
			for (int j = i + 1; j < c; j++)
				inner.push_back(first[j]);
			if (!optional || s.empty()) { // an optional extra word is left out
				const Common::String in = saidFirst(inner, groups, head);
				if (!in.empty()) {
					if (!s.empty())
						s += ' ';
					s += in;
				}
			} else if (groups) {
				saidFirst(inner, groups, nullptr);
			}
			i = c;
		}
	}
	return s;
}
} // anonymous namespace

Common::String VerbBar::Phrase::text() const {
	Common::String s = verb;
	if (!dobj.empty())
		s += (s.empty() ? "" : " ") + dobj;
	if (!iobj.empty()) {
		// the indirect object needs a joining word in a typed sentence
		Common::String prep = "with";
		if (verb == "give" || verb == "show" || verb == "throw" || verb == "hand" || verb == "sell")
			prep = "to";
		else if (verb == "put" || verb == "insert" || verb == "place" || verb == "drop")
			prep = "in";
		else if (verb == "use")
			prep = "on";
		s += " " + prep + " " + iobj;
	}
	return s;
}

void VerbBar::readRoomPhrases() {
	_phrases.clear();
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	const Common::Array<SegmentObj *> &segs = segMan->getSegments();
	for (uint sn = 0; sn < segs.size(); sn++) {
		if (!segs[sn] || segs[sn]->getType() != SEG_TYPE_SCRIPT)
			continue;
		phrasesOf((Script *)segs[sn], _phrases);
	}
	debug(1, "VerbBar: room %d understands %d sentences", _phrasesRoom, _phrases.size());
	for (uint i = 0; i < _phrases.size(); i++)
		debug(1, "VerbBar:   [%d] %s", _phrases[i].script, _phrases[i].text().c_str());
}

void VerbBar::dumpAllPhrases(const Common::String &path) {
	// every script's sentences, with every word each part accepts (for checking a walkthrough
	// against what the bar offers): script <tab> bar text <tab> verbs <tab> objects <tab> second objects
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	Common::List<ResourceId> ids = g_sci->getResMan()->listResources(kResourceTypeScript);
	Common::Array<Phrase> all;
	for (Common::List<ResourceId>::const_iterator it = ids.begin(); it != ids.end(); ++it) {
		const SegmentId seg = segMan->getScriptSegment(it->getNumber(), SCRIPT_GET_LOAD);
		if (seg)
			phrasesOf((Script *)segMan->getSegmentObj(seg), all);
	}
	auto words = [](const Common::Array<uint16> &groups) {
		Common::String s;
		for (uint g = 0; g < groups.size(); g++) {
			Common::Array<Common::String> w;
			g_sci->getVocabulary()->getWordsInGroup(groups[g], w);
			for (uint k = 0; k < w.size(); k++)
				s += (s.empty() ? "" : ",") + w[k];
		}
		return s;
	};
	Common::DumpFile f;
	if (!f.open(Common::Path(path), true))
		return;
	for (uint i = 0; i < all.size(); i++) {
		const Phrase &ph = all[i];
		f.writeString(Common::String::format("%d\t%s\t%s\t%s\t%s\n", ph.script, ph.text().c_str(), words(ph.verbGroups).c_str(),
		                                     words(ph.dobjGroups).c_str(), words(ph.iobjGroups).c_str()));
	}
	f.finalize();
	debug(1, "VerbBar: wrote %d sentences from %d scripts to %s", all.size(), ids.size(), path.c_str());

	// <path>.regions: script <tab> the region / locale scripts it adds with setRegions: or setLocales:
	// (from the bytecode: pushi selector, the argument count, then a pushi each), whose sentences a room also takes
	const Selector setRegions = g_sci->getKernel()->findSelector("setRegions");
	const Selector setLocales = g_sci->getKernel()->findSelector("setLocales");
	Common::DumpFile rf;
	if (setRegions < 0 || !rf.open(Common::Path(path + ".regions"), true))
		return;
	auto pushi = [](const byte *b, uint32 n, uint32 p, uint32 *len) -> int {
		// SCI0 pushi: 0x39 byte or 0x38 word
		if (p + 1 < n && b[p] == 0x39) { *len = 2; return b[p + 1]; }
		if (p + 2 < n && b[p] == 0x38) { *len = 3; return b[p + 1] | b[p + 2] << 8; }
		return -1;
	};
	for (Common::List<ResourceId>::const_iterator it = ids.begin(); it != ids.end(); ++it) {
		const SegmentId seg = segMan->getScriptSegment(it->getNumber(), SCRIPT_GET_LOAD);
		if (!seg)
			continue;
		Script *scr = (Script *)segMan->getSegmentObj(seg);
		const byte *b = scr->getBuf(0);
		const uint32 n = scr->getBufSize();
		Common::String regions;
		for (uint32 p = 0; p < n; p++) {
			uint32 len;
			const int sel = pushi(b, n, p, &len);
			if (sel < 0 || (sel != setRegions && sel != setLocales))
				continue;
			uint32 q = p + len;
			int argc = -1;
			if (q < n && (b[q] == 0x78 || b[q] == 0x79)) { argc = 1; q++; }      // push1
			else if (q < n && (b[q] == 0x7a || b[q] == 0x7b)) { argc = 2; q++; } // push2
			else { uint32 l2; argc = pushi(b, n, q, &l2); q += l2; }
			for (int a = 0; a < argc && argc < 8; a++) {
				uint32 l3;
				const int r = pushi(b, n, q, &l3);
				if (r < 0)
					break;
				regions += Common::String::format("%s%d", regions.empty() ? "" : ",", r);
				q += l3;
			}
		}
		if (!regions.empty())
			rf.writeString(Common::String::format("%d\t%s\n", scr->getScriptNumber(), regions.c_str()));
	}
	rf.finalize();
}

void VerbBar::phrasesOf(Script *scr, Common::Array<Phrase> &out) {
	{
		const offsetLookupArrayType *arr = scr->getOffsetArray();
		for (uint i = 0; i < arr->size(); i++) {
			if ((*arr)[i].type != SCI_SCR_OFFSET_TYPE_SAID)
				continue;
			const uint32 start = (*arr)[i].offset;
			const uint32 end = i + 1 < arr->size() ? (*arr)[i + 1].offset : scr->getBufSize();
			Common::Array<SaidTok> toks;
			for (uint32 p = start; p < end && p < scr->getBufSize();) {
				const byte b = *scr->getBuf(p);
				if (b == 0xff)
					break;
				if (b < 0xf0) {
					if (p + 1 >= scr->getBufSize())
						break;
					toks.push_back(SaidTok{true, (uint16)(b << 8 | *scr->getBuf(p + 1))});
					p += 2;
				} else {
					toks.push_back(SaidTok{false, b});
					p++;
				}
			}
			Common::Array<Common::Array<SaidTok> > parts = saidSplit(toks, 0, toks.size(), 0xf2);
			Phrase ph;
			ph.script = scr->getScriptNumber();
			uint16 vg = 0;
			ph.verb = saidFirst(parts[0], &ph.verbGroups, &vg);
			ph.verbGroup = vg;
			if (parts.size() > 1)
				ph.dobj = saidFirst(parts[1], &ph.dobjGroups, nullptr);
			if (parts.size() > 2)
				ph.iobj = saidFirst(parts[2], &ph.iobjGroups, nullptr);
			if (ph.verb.empty() && ph.dobj.empty())
				continue;
			out.push_back(ph);
		}
	}
}

Common::Array<uint16> VerbBar::groupsOf(const Common::String &word) const {
	Common::Array<uint16> out;
	Vocabulary *voc = g_sci->getVocabulary();
	if (!voc || word.empty())
		return out;
	ResultWordList r;
	voc->lookupWord(r, word.c_str(), word.size());
	for (ResultWordList::const_iterator it = r.begin(); it != r.end(); ++it)
		out.push_back(it->_group);
	return out;
}

Common::Array<Common::String> VerbBar::actionsFor(const Common::Array<uint16> &groups, bool itemOnly, const Common::String &word) const {
	// verbs that have their own icon (or aren't actions) stay out of the list
	static const char *const notActions[] = { "look", "smell", "listen", "talk", "ask", "tell", "inventory", "save",
		"restore", "restart", "quit", "pause", "help" };
	Common::Array<uint16> skip;
	for (int i = 0; i < ARRAYSIZE(notActions); i++) {
		Common::Array<uint16> g = groupsOf(notActions[i]);
		for (uint k = 0; k < g.size(); k++)
			skip.push_back(g[k]);
	}
	Common::Array<Common::String> out;
	const uint16 room = g_sci->getEngineState()->currentRoomNumber();
	// a looking sentence that also takes "search" ("look/search closet") is a doing one as "search"
	const Common::Array<uint16> searchGroups = groupsOf("search");
	for (uint i = 0; i < _phrases.size(); i++) {
		const Phrase &ph = _phrases[i];
		if (ph.verb.empty())
			continue;
		bool asSearch = false;
		if (Common::find(skip.begin(), skip.end(), ph.verbGroup) != skip.end()) {
			for (uint g = 0; g < searchGroups.size() && !asSearch; g++)
				asSearch = Common::find(ph.verbGroups.begin(), ph.verbGroups.end(), searchGroups[g]) != ph.verbGroups.end();
			if (!asSearch || ph.dobj.empty())
				continue;
		}
		// this room's own script, the area scripts rooms share (700-899), and the game's
		// global one for items; not a room left behind that is still loaded
		if (!(ph.script == room || (ph.script >= 700 && ph.script < 900) || ph.script == 0))
			continue;
		// only sentences that start with a verb (an optional verb leaves "in hull", "down")
		{
			static const char *const notVerbs[] = { "in", "into", "at", "on", "off", "up", "down", "out", "around",
				"below", "beneath", "under", "over", "through", "behind", "inside", "near", "beside", "across", "along",
				"from", "to", "with", "about", "above", "qa", "tp" };
			const char *sp = strchr(ph.verb.c_str(), ' ');
			const Common::String first = sp ? Common::String(ph.verb.c_str(), sp) : ph.verb;
			bool bad = false;
			for (int k = 0; k < ARRAYSIZE(notVerbs) && !bad; k++)
				bad = first == notVerbs[k];
			if (bad)
				continue;
		}
		if (ph.verb.contains('{') || ph.dobj.contains('{') || ph.iobj.contains('{') || ph.dobj.contains('*'))
			continue;
		bool match = groups.empty();
		for (uint g = 0; g < groups.size() && !match; g++)
			match = Common::find(ph.dobjGroups.begin(), ph.dobjGroups.end(), groups[g]) != ph.dobjGroups.end() ||
			        Common::find(ph.iobjGroups.begin(), ph.iobjGroups.end(), groups[g]) != ph.iobjGroups.end();
		if (!match)
			continue;
		// the game's own global sentences (script 0) only matter for what Roger carries
		if (ph.script == 0 && !itemOnly && groups.empty())
			continue;
		// say the thing by the word the player knows it by (the item's or the clicked thing's
		// name), where the pattern takes that word in place of its first alternative
		Phrase said = ph;
		if (asSearch)
			said.verb = "search";
		if (!word.empty()) {
			bool inD = false, inI = false;
			for (uint g = 0; g < groups.size(); g++) {
				inD |= Common::find(ph.dobjGroups.begin(), ph.dobjGroups.end(), groups[g]) != ph.dobjGroups.end();
				inI |= Common::find(ph.iobjGroups.begin(), ph.iobjGroups.end(), groups[g]) != ph.iobjGroups.end();
			}
			if (inD)
				said.dobj = word;
			else if (inI)
				said.iobj = word;
		}
		const Common::String t = said.text();
		if (Common::find(out.begin(), out.end(), t) == out.end())
			out.push_back(t);
	}
	// sentences about a thing first (the puzzles), bare verbs (yell, spit ...) last
	Common::Array<Common::String> withObj, bare;
	for (uint i = 0; i < out.size(); i++)
		(out[i].contains(' ') ? withObj : bare).push_back(out[i]);
	for (uint i = 0; i < bare.size(); i++)
		withObj.push_back(bare[i]);
	return withObj;
}

Common::Array<Common::String> VerbBar::rankedActions(const Common::String &nouns, const Common::String &item) const {
	// the sentences the room's scripts understand that fit the click, best first: the clicked thing (and
	// the item) in it and nothing else needed; the room's own script before the shared ones, then the
	// verbs for the hand in this order (going in, climbing, opening before getting ...), then the order
	// the script checks them in
	static const char *const handVerbs[] = { "climb", "enter", "board", "get", "open", "push", "pull", "turn",
		"press", "use", "search", "move", "close", "eat", "wear" };
	static const char *const itemVerbs[] = { "put", "use", "give", "insert", "throw", "attach", "pour", "show" };
	static const char *const notActions[] = { "look", "smell", "listen", "talk", "ask", "tell", "inventory", "save",
		"restore", "restart", "quit", "pause", "help" };
	auto groupsIn = [](const Common::Array<uint16> &have, const Common::Array<uint16> &want) {
		for (uint i = 0; i < want.size(); i++)
			if (Common::find(have.begin(), have.end(), want[i]) != have.end())
				return true;
		return false;
	};
	Common::Array<uint16> skip;
	for (int i = 0; i < ARRAYSIZE(notActions); i++) {
		const Common::Array<uint16> g = groupsOf(notActions[i]);
		for (uint k = 0; k < g.size(); k++)
			skip.push_back(g[k]);
	}
	const bool withItem = !item.empty();
	const char *const *verbs = withItem ? itemVerbs : handVerbs;
	const int nVerbs = withItem ? ARRAYSIZE(itemVerbs) : ARRAYSIZE(handVerbs);
	Common::Array<Common::Array<uint16> > verbGroups;
	for (int i = 0; i < nVerbs; i++)
		verbGroups.push_back(groupsOf(verbs[i]));
	const Common::Array<uint16> ig = withItem ? groupsOf(item) : Common::Array<uint16>();
	struct Ranked { int score; uint order; Common::String text; };
	Common::Array<Ranked> found;
	Common::Array<Common::String> out;
	if (withItem && ig.empty())
		return out;
	// a thing may go by several words the game keeps apart ("head,droid"): sentences about any of them
	Common::Array<Common::String> words;
	{
		Common::String cur;
		for (uint c = 0; c <= nouns.size(); c++) {
			if (c == nouns.size() || nouns[c] == ',') {
				words.push_back(cur);
				cur.clear();
			} else {
				cur += nouns[c];
			}
		}
	}

	const uint16 room = g_sci->getEngineState()->currentRoomNumber();
	if (!withItem && words.size() == 1 && (words[0].empty() || words[0] == "self")) {
		// the hand on Roger himself: the things he does on his own here ("stand", "jump", "sit", "get off"),
		// sentences with no object, the room's own first
		static const char *const selfVerbs[] = { "stand", "get", "jump", "climb", "sit", "duck", "crawl", "swim",
			"wait", "dance", "sleep", "lie" };
		// sitting or lying (not in his walking view, 0): getting up comes first, sitting down last
		int egoView = 0;
		{
			SegManager *segMan = g_sci->getEngineState()->_segMan;
			const reg_t e = ego();
			if (!e.isNull() && lookupSelector(segMan, e, SELECTOR(view), nullptr, nullptr) == kSelectorVariable)
				egoView = (int16)readSelectorValue(segMan, e, SELECTOR(view));
		}
		const bool down = egoView != 0;
		for (uint i = 0; i < _phrases.size(); i++) {
			const Phrase &ph = _phrases[i];
			if (ph.verb.empty() || !ph.dobj.empty() || !ph.iobj.empty() || ph.verb.contains('{') || ph.verb.contains('*'))
				continue;
			if (!(ph.script == room || (ph.script >= 700 && ph.script < 900) || ph.script == 0))
				continue;
			const char *sp = strchr(ph.verb.c_str(), ' ');
			const Common::String first = sp ? Common::String(ph.verb.c_str(), sp) : ph.verb;
			int v = 0;
			while (v < ARRAYSIZE(selfVerbs) && first != selfVerbs[v])
				v++;
			if (v == ARRAYSIZE(selfVerbs) || ph.verb == "get") // a bare "get" is a question, not a doing
				continue;
			if (ph.verb == "get up")
				v = 0; // standing up comes first, as "stand" (out of the pilot's seat before "get out")
			int score = (ph.script == room ? 200 : ph.script == 0 ? 0 : 100) + 50 - v;
			if (down && (first == "sit" || first == "lie" || first == "sleep"))
				score -= 300;
			if (down && first == "stand")
				score += 310; // "get up" can be taken for "get" (ordering food at Monolith Burger)
			else if (down && ph.verb == "get up")
				score += 300;
			// "get up" is taken for "get" where the room sells things; "stand up" is the same sentence
			const bool standUp = ph.verb == "get up" && groupsIn(ph.verbGroups, groupsOf("stand"));
			const Common::String text = standUp ? Common::String("stand up") : ph.verb;
			if (room == _lastSelfRoom && text == _lastSelf)
				score -= 1000; // just done: something else this time
			found.push_back(Ranked{score, i, text});
		}
		Common::sort(found.begin(), found.end(), [](const Ranked &a, const Ranked &b) {
			return a.score != b.score ? a.score > b.score : a.order < b.order;
		});
		for (uint i = 0; i < found.size(); i++)
			if (Common::find(out.begin(), out.end(), found[i].text) == out.end())
				out.push_back(found[i].text);
		debug(1, "VerbBar: actions for himself (view %d): %d, best '%s'", egoView, out.size(), out.empty() ? "" : out[0].c_str());
		return out;
	}
	for (uint w = 0; w < words.size(); w++) {
	const Common::String &noun = words[w];
	const Common::Array<uint16> ng = noun.empty() || noun == "self" ? Common::Array<uint16>() : groupsOf(noun);
	if (!withItem && ng.empty())
		continue;
	for (uint i = 0; i < _phrases.size(); i++) {
		const Phrase &ph = _phrases[i];
		// the item is one of a sentence's verb words ("eat[/food]": Monolith Burger's bag): the verb with it
		if (withItem && ph.script == room && !ph.verb.empty() && ph.dobj.empty() && ph.iobj.empty() &&
		    groupsIn(ph.verbGroups, ig) && !ph.verb.contains('{') && !ph.verb.contains('*')) {
			// he carries it already: never getting or buying it ("get[/food]" is ordering at the counter)
			static const char *const notForCarried[] = { "get", "take", "pick", "grab", "buy", "order", "purchase" };
			bool carriedVerb = false;
			for (int k = 0; k < ARRAYSIZE(notForCarried); k++)
				carriedVerb = carriedVerb || ph.verb == notForCarried[k] || ph.verb.hasPrefix(Common::String(notForCarried[k]) + " ");
			if (carriedVerb)
				continue;
			const Common::String t = ph.verb + " " + item;
			bool dup = false;
			for (uint k = 0; k < found.size() && !dup; k++)
				dup = found[k].text == t;
			if (!dup)
				found.push_back(Ranked{200 + 30, w * 10000 + i, t});
			continue;
		}
		// a bare noun in the room's own script ("reactor") sits under an outer "get>": the hand gets it
		if (ph.verb.empty() && !withItem && ph.script == room && ph.iobj.empty() && groupsIn(ph.dobjGroups, ng) &&
		    !isScenery(noun)) {
			// not when the room has a doing for it ("play astro": the Astro Chicken machine)
			bool doing = false;
			for (uint j = 0; j < _phrases.size() && !doing; j++) {
				const Phrase &p2 = _phrases[j];
				// (or takes it as one of its verb words: "climb[/ladder]" at the generator, room 74)
				doing = p2.script == room && !p2.verb.empty() && p2.iobj.empty() &&
				        (groupsIn(p2.dobjGroups, ng) || (p2.dobj.empty() && groupsIn(p2.verbGroups, ng))) &&
				        Common::find(skip.begin(), skip.end(), p2.verbGroup) == skip.end() && !p2.verb.hasPrefix("get") &&
				        !p2.verb.contains('{') && !p2.verb.contains('*');
			}
			if (doing)
				continue;
			const Common::String t = "get " + noun;
			bool dup = false;
			for (uint k = 0; k < found.size() && !dup; k++)
				dup = found[k].text == t;
			if (!dup)
				found.push_back(Ranked{200 + 45, w * 10000 + i, t});
			continue;
		}
		// the thing is one of the sentence's verb words ("climb" takes "ladder" as a verb: "ladder up"): say it bare
		// (an area script's too: "zap" takes "trash" in all ScumSoft's offices)
		if (!withItem && (ph.script == room || (ph.script >= 700 && ph.script < 900)) && !ph.verb.empty() &&
		    ph.dobj.empty() && ph.iobj.empty() &&
		    groupsIn(ph.verbGroups, ng) && Common::find(skip.begin(), skip.end(), ph.verbGroup) == skip.end()) {
			// a sentence that also takes "in"/"on" ("climb in grabber") is going in: say it so, it wins;
			// one that takes "up" is climbing up the thing; else the verb alone ("climb" at the ladder)
			Common::String t = ph.text();
			int score = (ph.script == room ? 200 : 100) + 50 + 10;
			// leaving a place ("exit" takes "closet") is not what the hand on it means first
			const Common::Array<uint16> exitG = groupsOf("exit");
			if (!exitG.empty() && groupsIn(ph.verbGroups, exitG))
				score -= 100;
			static const char *const preps[] = { "in", "into", "on", "onto", "up", "down" }; // (down: off the generator's top, room 75)
			for (int k = 0; k < ARRAYSIZE(preps); k++) {
				const Common::Array<uint16> pg = groupsOf(preps[k]);
				if (!pg.empty() && groupsIn(ph.verbGroups, pg)) {
					// the verb may carry its preposition already ("get in")
					t = ph.verb.contains(' ') ? ph.verb + " " + noun : ph.verb + " " + preps[k] + " " + noun;
					score += k < 4 ? 60 : -20;
					break;
				}
			}
			// the bare verb ("copy", which takes "photo") after getting the thing, where the room has a
			// sentence for getting it ("get photo" off the wall in room 92)
			if (t == ph.text()) {
				const Common::Array<uint16> getG = groupsOf("get");
				bool gettable = false;
				for (uint k = 0; k < _phrases.size() && !gettable && !getG.empty(); k++)
					gettable = _phrases[k].script == room && groupsIn(_phrases[k].verbGroups, getG) &&
					           groupsIn(_phrases[k].dobjGroups, ng);
				if (gettable)
					score -= 20;
			}
			// a box that names a thing and a verb for it ("orat,buy": what Fester holds up): the verb with the thing
			if (t == ph.text() && w > 0 && !words[0].empty() && words[0] != noun)
				t = ph.verb + " " + words[0];
			// going back down (out of the room, the way he came): after getting things
			const Common::Array<uint16> downG = groupsOf("down");
			if (t == ph.text() && !downG.empty() && groupsIn(ph.verbGroups, downG))
				score -= 20;
			bool dup = false;
			for (uint k = 0; k < found.size() && !dup; k++)
				dup = found[k].text == t;
			if (!dup)
				found.push_back(Ranked{score, w * 10000 + i, t});
			continue;
		}
		if (ph.verb.empty())
			continue;
		// a looking sentence that also takes "search" ("look/search closet"): the hand searches
		bool asSearch = false;
		if (Common::find(skip.begin(), skip.end(), ph.verbGroup) != skip.end()) {
			const Common::Array<uint16> searchG = groupsOf("search");
			asSearch = !withItem && !ph.dobj.empty() && !searchG.empty() && groupsIn(ph.verbGroups, searchG);
			if (!asSearch)
				continue;
		}
		if (!(ph.script == room || (ph.script >= 700 && ph.script < 900) || ph.script == 0))
			continue;
		if (ph.verb.contains('{') || ph.dobj.contains('{') || ph.iobj.contains('{') || ph.dobj.contains('*') ||
		    ph.iobj.contains('*') || ph.verb.contains('*') || ph.verb.hasPrefix("any"))
			continue;
		// the hand gives or shows nothing: those need an item and someone to take it
		if (!withItem && (ph.verb.hasPrefix("give") || ph.verb.hasPrefix("show") || ph.verb.hasPrefix("throw")))
			continue;
		{
			// a sentence that starts with a preposition is part of a look ("look in pit"), not a doing
			static const char *const notVerbs[] = { "in", "into", "at", "on", "off", "up", "down", "out", "around",
				"below", "beneath", "under", "over", "through", "behind", "inside", "near", "beside", "across", "along",
				"from", "to", "with", "about", "above", "qa", "tp" };
			const char *sp = strchr(ph.verb.c_str(), ' ');
			const Common::String first = sp ? Common::String(ph.verb.c_str(), sp) : ph.verb;
			bool bad = false;
			for (int k = 0; k < ARRAYSIZE(notVerbs) && !bad; k++)
				bad = first == notVerbs[k];
			if (bad)
				continue;
		}
		Phrase said = ph;
		if (asSearch)
			said.verb = "search";
		bool itemAlone = false;
		if (!withItem) {
			// the hand: the thing as the object, nothing more wanted
			if (!groupsIn(ph.dobjGroups, ng) || !ph.iobj.empty())
				continue;
			said.dobj = noun;
		} else if (!ng.empty()) {
			// an item on a thing: both in the sentence
			if (groupsIn(ph.dobjGroups, ig) && groupsIn(ph.iobjGroups, ng)) {
				said.dobj = item;
				said.iobj = noun;
			} else if (groupsIn(ph.dobjGroups, ng) && groupsIn(ph.iobjGroups, ig)) {
				said.dobj = noun;
				said.iobj = item;
			} else if (ph.script == room && ph.iobj.empty() && groupsIn(ph.dobjGroups, ig)) {
				// the room's own sentence about the item alone ("put ladder" where it goes): after any
				// sentence that takes both
				said.dobj = item;
				itemAlone = true;
			} else {
				continue;
			}
		} else {
			// an item on nothing: a sentence about the item alone
			if (!groupsIn(ph.dobjGroups, ig) || !ph.iobj.empty())
				continue;
			said.dobj = item;
		}
		int score = ph.script == room ? 200 : ph.script == 0 ? 0 : 100;
		int v = 0;
		while (v < nVerbs && !groupsIn(ph.verbGroups, verbGroups[v]))
			v++;
		score += v < nVerbs ? 50 - v : 10;
		// going in ("get in pod", "climb into ...") is what the hand means first
		// (but the item on its own place, the picture on the wall it came from: putting it back first)
		if (itemAlone)
			score += groupsIn(ng, ig) ? 100 : -150;
		// searching the place clicked comes first (its box's first word: "search closet" before "get
		// coveralls" found there)
		if (asSearch && w == 0)
			score += 45;
		if (!withItem && (ph.verb.contains(" in") || ph.verb.contains(" into")))
			score += 60;
		const Common::String t = said.text();
		bool dup = false;
		for (uint k = 0; k < found.size() && !dup; k++)
			if (found[k].text == t) {
				dup = true;
				found[k].score = MAX(found[k].score, score);
			}
		if (!dup)
			found.push_back(Ranked{score, w * 10000 + i, t});
	}
	}
	// best first; the first one the script checks wins a tie
	Common::sort(found.begin(), found.end(), [](const Ranked &a, const Ranked &b) {
		return a.score != b.score ? a.score > b.score : a.order < b.order;
	});
	Common::String all;
	for (uint k = 0; k < found.size(); k++) {
		out.push_back(found[k].text);
		all += Common::String::format("%s'%s' %d", k ? ", " : "", found[k].text.c_str(), found[k].score);
	}
	debug(1, "VerbBar: actions for '%s'%s%s: %d, best '%s'", nouns.c_str(), withItem ? " with " : "", item.c_str(), out.size(),
	      out.empty() ? "" : out[0].c_str());
	debug(2, "VerbBar:   %s", all.c_str());
	return out;
}

Common::String VerbBar::nextAction(const Common::String &noun, const Common::String &item) {
	// the best one; the same thing clicked again soon after (the game said no, say) does the next one
	const Common::Array<Common::String> all = rankedActions(noun, item);
	if (all.empty())
		return Common::String();
	const uint32 now = g_system->getMillis();
	if (item.empty() && (noun.empty() || noun == "self")) {
		// the hand on himself: what he did last goes to the back of the list (rankedActions), so
		// again is the next thing ("stand up" when he stands already: "get out")
		_lastSelf = all[0];
		_lastSelfRoom = g_sci->getEngineState()->currentRoomNumber();
		_repeatKey.clear();
		return all[0];
	}
	const Common::String key = item + "|" + noun;
	if (key == _repeatKey && now - _repeatTime < 15000)
		_repeatIndex = (_repeatIndex + 1) % all.size();
	else
		_repeatIndex = 0;
	_repeatKey = key;
	_repeatTime = now;
	return all[_repeatIndex];
}

bool VerbBar::knowsSentence(const Common::String &sentence) const {
	if (Common::find(_doneSentences.begin(), _doneSentences.end(), sentence) != _doneSentences.end())
		return true; // done before (or typed)
	// its verb and every thing it names, all in one message the game showed
	static const char *const linkWords[] = { "in", "into", "on", "onto", "up", "down", "at", "to", "with", "from",
		"off", "out", "the", "a", "an" };
	Common::Array<Common::Array<uint16> > need;
	Common::String w;
	bool first = true;
	for (uint i = 0; i <= sentence.size(); i++) {
		if (i < sentence.size() && sentence[i] != ' ') {
			w += sentence[i];
			continue;
		}
		if (w.empty())
			continue;
		bool link = false;
		for (int k = 0; k < ARRAYSIZE(linkWords) && !link; k++)
			link = w == linkWords[k];
		if (!link || first) {
			const Common::Array<uint16> g = groupsOf(w);
			if (g.empty())
				return false;
			need.push_back(g);
		}
		first = false;
		w.clear();
	}
	if (need.empty())
		return false;
	for (uint m = 0; m < _heard.size(); m++) {
		bool all = true;
		for (uint n = 0; n < need.size() && all; n++) {
			bool any = false;
			for (uint k = 0; k < need[n].size() && !any; k++)
				any = Common::find(_heard[m].begin(), _heard[m].end(), need[n][k]) != _heard[m].end();
			all = any;
		}
		if (all)
			return true;
	}
	return false;
}

bool VerbBar::offerChoices(const Common::String &nouns, const Common::String &item, const Common::String &best,
                           const Common::Point &low, reg_t actor, const Common::String &noun) {
	const Common::Array<Common::String> all = rankedActions(nouns, item);
	Common::Array<Common::String> offer;
	offer.push_back(best);
	for (uint i = 0; i < all.size() && offer.size() < 6; i++)
		if (all[i] != best && knowsSentence(all[i]))
			offer.push_back(all[i]);
	if (offer.size() < 2)
		return false;
	Common::String list;
	for (uint i = 0; i < offer.size(); i++)
		list += (i ? " | " : "") + offer[i];
	debug(1, "VerbBar: known choices for '%s': %s", nouns.c_str(), list.c_str());
	_menuAct = true;
	_menuLow = low;
	_menuActor = actor;
	_menuNoun = noun;
	openMenu(offer);
	return true;
}

void VerbBar::act(const Common::Array<Common::String> &choices, const Common::String &fallback) {
	if (choices.size() == 1)
		type(choices[0]);
	else if (choices.size() > 1)
		openMenu(choices);
	else if (!fallback.empty())
		type(fallback);
}

void VerbBar::openMenu(const Common::Array<Common::String> &choices) {
	_menuItems = choices;
	if (_menuItems.size() > 42)
		_menuItems.resize(42);
	_menuShown = true;
	_barShown = false;
	buildMenu();
	markDirty(Common::Rect(0, 0, 320, 200));
}

void VerbBar::buildMenu() {
	// SQ4-style grey window: a title, then the sentences in one or two columns of buttons
	const int cols = _menuItems.size() > 24 ? 3 : _menuItems.size() > 8 ? 2 : 1;
	const int rowH = cols == 3 ? 36 : 44, colW = cols == 3 ? 392 : 380, pad = 12, titleH = 46;
	const int rows = (_menuItems.size() + cols - 1) / cols;
	Image &m = _menuNow;
	m.w = pad * 2 + cols * colW + (cols - 1) * pad;
	m.h = titleH + rows * (rowH + 6) + pad;
	m.rgba.resize(m.w * m.h * 4); memset(m.rgba.data(), 255, m.rgba.size());
	fillRect(m, Common::Rect(0, 0, m.w, m.h), 176, 172, 164);
	frameRect(m, Common::Rect(0, 0, m.w, m.h), 3, 232, 228, 220);
	frameRect(m, Common::Rect(0, 0, m.w, m.h), 1, 40, 38, 36);
	drawText(m, "Do what?", Common::Rect(0, 6, m.w, titleH - 4), 30, 30, 30);
	_menuRows.clear();
	for (uint i = 0; i < _menuItems.size(); i++) {
		const int c = i / rows, r = i % rows;
		const Common::Rect row(pad + c * (colW + pad), titleH + r * (rowH + 6), pad + c * (colW + pad) + colW, titleH + r * (rowH + 6) + rowH);
		fillRect(m, row, 200, 196, 188);
		frameRect(m, row, 2, 112, 108, 100);
		drawText(m, _menuItems[i], Common::Rect(row.left + 6, row.top, row.right - 6, row.bottom), 20, 20, 20);
		_menuRows.push_back(row);
	}
	const int x = (320 * kScale - m.w) / 2, y = MAX<int>(8, (200 * kScale - m.h) / 2);
	_menuHi = Common::Rect(x, y, x + m.w, y + m.h);
}

bool VerbBar::menuRowAt(const Common::String &text, Common::Point &hi) const {
	if (_menuShown) {
		for (uint i = 0; i < _menuItems.size() && i < _menuRows.size(); i++)
			if (_menuItems[i] == text) {
				hi = Common::Point(_menuHi.left + _menuRows[i].left + _menuRows[i].width() / 2,
				                   _menuHi.top + _menuRows[i].top + _menuRows[i].height() / 2);
				return true;
			}
	}
	Common::String rows;
	for (uint i = 0; i < _menuItems.size(); i++)
		rows += (rows.empty() ? "" : " | ") + _menuItems[i];
	debug(1, "VerbBar: CHOOSE FAILED: no '%s' in the window (%s): %s", text.c_str(), _menuShown ? "shown" : "not shown", rows.c_str());
	return false;
}

void VerbBar::clickMenu(const Common::Point &hi) {
	_menuShown = false;
	markDirty(Common::Rect(0, 0, 320, 200));
	const bool there = _menuAct;
	_menuAct = false;
	if (!_menuHi.contains(hi))
		return; // a click off the window: nothing
	const Common::Point p(hi.x - _menuHi.left, hi.y - _menuHi.top);
	for (uint i = 0; i < _menuRows.size(); i++)
		if (_menuRows[i].contains(p)) {
			if (there)
				actThere(_menuItems[i], _menuLow, _menuActor, _menuNoun); // walk over first, as one choice would
			else
				type(_menuItems[i]);
			return;
		}
}

bool VerbBar::egoPos(Common::Point &local) const {
	const reg_t e = ego();
	if (e.isNull())
		return false;
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	if (lookupSelector(segMan, e, SELECTOR(x), nullptr, nullptr) != kSelectorVariable)
		return false;
	local.x = (int16)readSelectorValue(segMan, e, SELECTOR(x));
	local.y = (int16)readSelectorValue(segMan, e, SELECTOR(y));
	return true;
}

bool VerbBar::planWalk(const Common::Point &screenTarget) {
	_walk.clear();
	_walkLeg = 0;
	_walkTarget = screenTarget;
	_walkRoom = g_sci->getEngineState()->currentRoomNumber();
	_planStraight = false;
	_planBlocked = false;
	if (!g_sci->_gfxScreen || !g_sci->_gfxPorts || !g_sci->_gfxPorts->_picWind || !g_sci->_gfxAnimate)
		return false;
	// a room file line "plain": the game's own click-to-walk only (ScumSoft's hallway is a treadmill: he
	// walks on the spot while the corridor goes by, which looks to the planner like being stuck)
	if (roomFlag(_walkRoom, "plain"))
		return false;
	SegManager *segMan = g_sci->getEngineState()->_segMan;
	const reg_t e = ego();
	Common::Point start;
	if (e.isNull() || !egoPos(start))
		return false;
	// only while Roger is on screen (not in the intro or a close-up)
	{
		bool shown = false;
		const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end() && !shown; ++it)
			shown = it->object == e;
		if (!shown)
			return false;
	}
	if (lookupSelector(segMan, e, SELECTOR(illegalBits), nullptr, nullptr) != kSelectorVariable ||
	    lookupSelector(segMan, e, SELECTOR(brLeft), nullptr, nullptr) != kSelectorVariable)
		return false;
	const uint16 illegal = readSelectorValue(segMan, e, SELECTOR(illegalBits));

	const Port *pic = g_sci->_gfxPorts->_picWind;
	_picTop = pic->top;
	_picLeft = pic->left;
	const int W = MIN<int>(pic->rect.width(), 320 - _picLeft), H = MIN<int>(pic->rect.height(), 200 - _picTop);
	Common::Point target(screenTarget.x - _picLeft, screenTarget.y - _picTop);
	if (W <= 0 || H <= 0 || target.y < 0)
		return false;
	target.x = CLIP<int16>(target.x, 0, W - 1);
	target.y = CLIP<int16>(target.y, 0, H - 1);

	// Roger's feet: the base rectangle the game tests against the control map, relative to his x, y
	int dl = (int16)readSelectorValue(segMan, e, SELECTOR(brLeft)) - start.x;
	int dr = (int16)readSelectorValue(segMan, e, SELECTOR(brRight)) - start.x;
	const int dt = (int16)readSelectorValue(segMan, e, SELECTOR(brTop)) - start.y;
	const int db = (int16)readSelectorValue(segMan, e, SELECTOR(brBottom)) - start.y;
	// The feet are as wide as the cel he is showing, which changes as he turns: plan with the
	// widest cel of his view, so a gap he only fits through sideways isn't taken.
	if (lookupSelector(segMan, e, SELECTOR(view), nullptr, nullptr) == kSelectorVariable) {
		const GuiResourceId viewId = (GuiResourceId)readSelectorValue(segMan, e, SELECTOR(view));
		if (g_sci->getResMan()->testResource(ResourceId(kResourceTypeView, viewId))) {
			GfxView *v = g_sci->_gfxCache->getView(viewId);
			int widest = dr - dl;
			for (int l = 0; v && l < v->getLoopCount(); l++)
				for (int c = 0; c < v->getCelCount(l); c++)
					widest = MAX<int>(widest, v->getWidth(l, c));
			dl = -(widest / 2);
			dr = dl + widest;
		}
	}
	// spots where Roger was stopped by something the control map doesn't show
	const uint16 room = g_sci->getEngineState()->currentRoomNumber();
	if (room != _learnedRoom) {
		_learned.clear();
		_learnedRoom = room;
	}

	// the room's Blocks and Cages (ego observeBlocks:): rectangles his feet may not touch / must stay in,
	// which the control map doesn't show
	Common::Array<Common::Rect> blocks, cages;
	{
		const Selector bs = g_sci->getKernel()->findSelector("blocks");
		if (bs != -1 && lookupSelector(segMan, e, bs, nullptr, nullptr) == kSelectorVariable) {
			const reg_t set = readSelector(segMan, e, bs);
			List *list = set.isNull() ? nullptr : segMan->lookupList(readSelector(segMan, set, SELECTOR(elements)));
			for (reg_t n = list ? list->first : NULL_REG; !n.isNull();) {
				Node *node = segMan->lookupNode(n);
				if (!node)
					break;
				const reg_t b = node->value;
				Kernel *k = g_sci->getKernel();
				const Selector sT = k->findSelector("top"), sL = k->findSelector("left"), sR = k->findSelector("right"),
				               sB = k->findSelector("bottom");
				if (sT != -1 && sL != -1 && sR != -1 && sB != -1 &&
				    lookupSelector(segMan, b, sT, nullptr, nullptr) == kSelectorVariable) {
					const Common::Rect r((int16)readSelectorValue(segMan, b, sL), (int16)readSelectorValue(segMan, b, sT),
					                     (int16)readSelectorValue(segMan, b, sR), (int16)readSelectorValue(segMan, b, sB));
					// a Cage holds him in; anything else (Block) keeps him out
					bool cage = false;
					reg_t c = b;
					for (int depth = 0; depth < 8 && !c.isNull() && !cage; depth++) {
						const Object *o = segMan->getObject(c);
						cage = Common::String(segMan->getObjectName(c)) == "Cage";
						c = o ? o->getSuperClassSelector() : NULL_REG;
					}
					(cage ? cages : blocks).push_back(r);
					debug(1, "VerbBar: %s %s %d,%d-%d,%d", cage ? "cage" : "block", segMan->getObjectName(b), r.left, r.top, r.right, r.bottom);
				}
				n = node->succ;
			}
		}
	}

	GfxScreen *scr = g_sci->_gfxScreen;
	// the room's horizon: Roger never walks above it (the game stops him there, or takes him
	// out of the room), so the walk must stay below it
	int horizon = -1;
	{
		const reg_t room = g_sci->getEngineState()->variables[VAR_GLOBAL][kGlobalVarCurrentRoom];
		const Selector hs = g_sci->getKernel()->findSelector("horizon");
		if (hs != -1 && !room.isNull() && lookupSelector(segMan, room, hs, nullptr, nullptr) == kSelectorVariable)
			horizon = (int16)readSelector(segMan, room, hs).getOffset();
	}
	// A click near an edge of the room (or just above the horizon) means "go out that way":
	// aim for the edge itself, and if Roger can get there, walk him on through it at the end.
	enum { kNoExit, kWest, kEast, kSouth, kNorth };
	int exitDir = kNoExit;
	if (_walkAct || _planNoExit)
		; // an action's walk stays in the room (and a way box's walk to its stand spot)
	else if (target.x < 16)
		exitDir = kWest;
	else if (target.x >= W - 16)
		exitDir = kEast;
	else if (target.y >= H - 12)
		exitDir = kSouth;
	else if (horizon >= 0 && target.y <= horizon + 10)
		exitDir = kNorth;
	switch (exitDir) {
	case kWest: target.x = 0; break;
	case kEast: target.x = W - 1; break;
	case kSouth: target.y = H - 1; break;
	case kNorth: target.y = horizon + 1; break;
	default: break;
	}
	_walkExit = 0;
	if (horizon >= 0 && target.y <= horizon)
		target.y = MIN<int>(horizon + 1, H - 1);

	// Ground marked in a colour the game doesn't stop him on is where its scripts do something: a
	// ledge he falls from (room 7), a doorway, a trap. Walk only on plain floor, the colours he stands
	// on now, and the colour of the clicked spot when the player clicked there to walk; an exit walk
	// may cross anything (the way out is often such a patch).
	// An exit walk tries plain floor first too (Ortega's cliff edges are thin lines of such colours:
	// crossing one is a fall into the lava); only when no edge is reachable that way does it cross them.
	uint16 allowed = 1;
	for (int y = start.y - 1; y <= start.y; y++)
		for (int x = start.x - 1; x <= start.x + 1; x++)
			if (x >= 0 && y >= 0 && x < W && y < H)
				allowed |= 1 << scr->getControl(x + _picLeft, y + _picTop);
	// the clicked spot's own colour: a walk click there, or a stand spot from the room file
	if (exitDir == kNoExit && (!_walkAct || _walkNear.isEmpty()))
		allowed |= 1 << scr->getControl(target.x + _picLeft, target.y + _picTop);
	// blocked control pixels, summed so any rectangle can be tested at once
	Common::Array<int> sum((W + 1) * (H + 1), 0);
	auto buildSum = [&]() {
		const uint16 blockedBits = illegal | (uint16)~allowed;
		for (int y = 0; y < H; y++)
			for (int x = 0; x < W; x++) {
				const int blocked = (blockedBits & (1 << scr->getControl(x + _picLeft, y + _picTop))) ? 1 : 0;
				sum[(y + 1) * (W + 1) + x + 1] = blocked + sum[y * (W + 1) + x + 1] + sum[(y + 1) * (W + 1) + x] - sum[y * (W + 1) + x];
			}
	};
	buildSum();
	// his feet at x, y (grown by mx, my: room to spare for the game's steps of 3 across and 2 down)
	auto fits = [&](int x, int y, int mx, int my) {
		if (y <= horizon)
			return false;
		for (uint k = 0; k < _learned.size(); k++)
			if (_learned[k].contains(x, y))
				return false;
		const Common::Rect feet(x + dl - mx, y + dt - my, x + dr + mx, y + db + my);
		for (uint k = 0; k < blocks.size(); k++)
			if (feet.intersects(blocks[k]))
				return false;
		for (uint k = 0; k < cages.size(); k++)
			if (!cages[k].contains(feet))
				return false;
		const int x0 = CLIP<int>(feet.left, 0, W), x1 = CLIP<int>(feet.right, 0, W);
		const int y0 = CLIP<int>(feet.top, 0, H), y1 = CLIP<int>(feet.bottom, 0, H);
		if (x0 >= x1 || y0 >= y1)
			return true;
		return sum[y1 * (W + 1) + x1] - sum[y0 * (W + 1) + x1] - sum[y1 * (W + 1) + x0] + sum[y0 * (W + 1) + x0] == 0;
	};
	enum { kMarginX = 3, kMarginY = 2 };
	auto canStand = [&](int x, int y) { return fits(x, y, 0, 0); };
	auto roomy = [&](int x, int y) { return fits(x, y, kMarginX, kMarginY); };
	// a straight leg: clear for his feet all the way, with room to spare where both ends have it
	auto clearLine = [&](const Common::Point &a, const Common::Point &b) {
		const bool spare = roomy(a.x, a.y) && roomy(b.x, b.y);
		// a whole pixel at a time along the long side; across, the game's steps round to either
		// pixel where the line falls between two (a long shallow leg drifts a row): test both
		const int n = MAX(ABS(b.x - a.x), ABS(b.y - a.y));
		for (int i = 1; i <= n; i++) {
			const int nx = (b.x - a.x) * i, ny = (b.y - a.y) * i;
			const int x0 = a.x + (nx >= 0 ? nx / n : -((-nx + n - 1) / n)), x1 = a.x + (nx >= 0 ? (nx + n - 1) / n : -(-nx / n));
			const int y0 = a.y + (ny >= 0 ? ny / n : -((-ny + n - 1) / n)), y1 = a.y + (ny >= 0 ? (ny + n - 1) / n : -(-ny / n));
			for (int x = x0; x <= x1; x++)
				for (int y = y0; y <= y1; y++)
					if (spare ? !roomy(x, y) : !canStand(x, y))
						return false;
		}
		return true;
	};

	if (exitDir == kNoExit && canStand(target.x, target.y) && clearLine(start, target))
		return _planStraight = true, false; // a straight walk: the game does that itself

	// shortest walk over the room (Dijkstra, 8 directions), from where Roger stands
	const int N = W * H;
	Common::Array<float> dist(N, 1e30f);
	Common::Array<int> from(N, -1);
	struct Q { float d; int i; };
	Common::Array<Q> heap;
	auto push = [&](float d, int i) {
		heap.push_back(Q{d, i});
		uint c = heap.size() - 1;
		while (c > 0 && heap[(c - 1) / 2].d > heap[c].d) {
			SWAP(heap[(c - 1) / 2], heap[c]);
			c = (c - 1) / 2;
		}
	};
	auto pop = [&]() {
		Q top = heap[0];
		heap[0] = heap.back();
		heap.pop_back();
		uint c = 0;
		for (;;) {
			uint l = c * 2 + 1, r = l + 1, m = c;
			if (l < heap.size() && heap[l].d < heap[m].d) m = l;
			if (r < heap.size() && heap[r].d < heap[m].d) m = r;
			if (m == c) break;
			SWAP(heap[m], heap[c]);
			c = m;
		}
		return top;
	};
	const int s0 = CLIP<int>(start.y, 0, H - 1) * W + CLIP<int>(start.x, 0, W - 1);
	static const int dx[8] = { 1, -1, 0, 0, 1, 1, -1, -1 }, dy[8] = { 0, 0, 1, -1, 1, -1, 1, -1 };
	static const float cost[8] = { 1, 1, 1, 1, 1.4142f, 1.4142f, 1.4142f, 1.4142f };
	int best = -1;
	long bestD = 0x7fffffff;
	auto search = [&]() {
	for (int i = 0; i < N; i++) {
		dist[i] = 1e30f;
		from[i] = -1;
	}
	heap.clear();
	dist[s0] = 0;
	push(0, s0);
	while (!heap.empty()) {
		const Q q = pop();
		if (q.d > dist[q.i])
			continue;
		const int x = q.i % W, y = q.i / W;
		for (int k = 0; k < 8; k++) {
			const int nx = x + dx[k], ny = y + dy[k];
			if (nx < 0 || ny < 0 || nx >= W || ny >= H || !canStand(nx, ny))
				continue;
			const int ni = ny * W + nx;
			// tight spots (closer to a wall than his steps) cost more: the path keeps to open floor
			const float nd = q.d + cost[k] * (roomy(nx, ny) ? 1.0f : 4.0f);
			if (nd < dist[ni]) {
				dist[ni] = nd;
				from[ni] = q.i;
				push(nd, ni);
			}
		}
	}

	// the reachable spot nearest the click (the click itself when Roger can get there); for an
	// action on a thing, a spot inside its box beats any outside it
	best = -1;
	bestD = 0x7fffffff;
	for (int i = 0; i < N; i++) {
		if (dist[i] > 1e29f)
			continue;
		const long ddx = i % W - target.x, ddy = i / W - target.y;
		const long d2 = ddx * ddx + ddy * ddy + (_walkNear.isEmpty() || _walkNear.contains(i % W, i / W) ? 0 : 1000000);
		if (d2 < bestD || (d2 == bestD && dist[i] < dist[best])) {
			bestD = d2;
			best = i;
		}
	}
	};
	search();
	// filled patches of a control colour (many pixels with all four neighbours the same), as against the
	// thin lines round a cliff or a ledge (Ortega: crossing one is a fall into the lava or off the dome)
	int inner[16] = { 0 };
	for (int y = 1; y < H - 1; y++)
		for (int x = 1; x < W - 1; x++) {
			const int c = scr->getControl(x + _picLeft, y + _picTop);
			if (c && scr->getControl(x - 1 + _picLeft, y + _picTop) == c && scr->getControl(x + 1 + _picLeft, y + _picTop) == c &&
			    scr->getControl(x + _picLeft, y - 1 + _picTop) == c && scr->getControl(x + _picLeft, y + 1 + _picTop) == c)
				inner[c]++;
		}
	uint16 patches = 0;
	for (int c = 1; c < 16; c++)
		if (inner[c] >= 100)
			patches |= 1 << c;
	// Marked ground between him and a walk click (the bands of a dune he climbs, room 47; the ramp down to
	// the research station, room 69): when keeping off it leaves him far from the click, the player meant
	// to cross it. An action's walk crosses only filled patches: the player didn't point the way. Unless it
	// goes to a stand spot from the room file: a known place, reached as a walk click there would be.
	const bool strictAct = _walkAct && !_walkStandSpot;
	if (exitDir == kNoExit && allowed != 0xffff && bestD > 12 * 12 && (!strictAct || (allowed | patches) != allowed)) {
		const int keptOff = best;
		const long keptD = bestD;
		const uint16 kept = allowed;
		allowed = strictAct ? (allowed | patches) : 0xffff;
		buildSum();
		search();
		if (bestD + 64 < keptD)
			debug(1, "VerbBar: walk crosses marked ground to get near the click (%04x)", allowed);
		else {
			best = keptOff; // no nearer that way either (dist/from are from the second search: redo the first)
			allowed = kept;
			buildSum();
			search();
		}
	}
	// The exit is only taken when Roger can reach that edge (else it is a wall, not a way out).
	// The way out may be further along the edge than the click: take the reachable edge spot
	// nearest the click.
	auto onEdge = [&](int i) {
		const int x = i % W, y = i / W;
		return (exitDir == kWest && x <= 3) || (exitDir == kEast && x >= W - 4) ||
		       (exitDir == kSouth && y >= H - 4) || (exitDir == kNorth && y <= horizon + 3);
	};
	if (exitDir != kNoExit) {
		bool reached = false;
		for (int i = 0; i < N && !reached; i++)
			reached = dist[i] <= 1e29f && onEdge(i);
		if (!reached) {
			// the way out may be a marked patch at the edge: also the patch colours found along that edge
			// (filled ones only, not the thin lines round a cliff)
			const uint16 safe = allowed;
			for (int i = 0; i < N; i++)
				if (onEdge(i)) {
					const int c = scr->getControl(i % W + _picLeft, i / W + _picTop);
					if (inner[c] >= 20)
						allowed |= 1 << c;
				}
			if (allowed != safe) {
				buildSum();
				search();
				for (int i = 0; i < N && !reached; i++)
					reached = dist[i] <= 1e29f && onEdge(i);
			}
			if (!reached) {
				// else every filled patch (a rock bridge over Ortega's crevice, room 66)
				const uint16 before = allowed;
				allowed |= patches;
				if (allowed != before) {
					buildSum();
					search();
					for (int i = 0; i < N && !reached; i++)
						reached = dist[i] <= 1e29f && onEdge(i);
				}
			}
			if (reached)
				debug(1, "VerbBar: exit walk crosses marked ground (%04x)", allowed);
			else {
				// no safe way out there (a chasm, a cliff): as near as he safely gets, and no further
				debug(1, "VerbBar: no safe way out that way: walking near it");
				allowed = safe;
				buildSum();
				search();
				exitDir = kNoExit;
			}
		}
	}
	if (best < 0) {
		debug(1, "VerbBar: no walk from (%d,%d): he can't move (colours allowed %04x, illegal %04x)", start.x, start.y, allowed, illegal);
		return false;
	}
	if (exitDir != kNoExit) {
		int edgeBest = -1;
		long edgeD = 0x7fffffff;
		// keep clear of marked lines near the way out: the next room's ground may end there (Ortega's
		// cliffs go on past the edge), so a spot well inside the open ground beats the one nearest the click
		auto blockedIn = [&](int x0, int y0, int x1, int y1) {
			x0 = CLIP(x0, 0, W); x1 = CLIP(x1, 0, W); y0 = CLIP(y0, 0, H); y1 = CLIP(y1, 0, H);
			return sum[y1 * (W + 1) + x1] - sum[y0 * (W + 1) + x1] - sum[y1 * (W + 1) + x0] + sum[y0 * (W + 1) + x0];
		};
		for (int i = 0; i < N; i++) {
			if (dist[i] > 1e29f || !onEdge(i))
				continue;
			const int x = i % W, y = i / W;
			const long ddx = x - target.x, ddy = y - target.y;
			const long d = ddx * ddx + ddy * ddy + (blockedIn(x - 15, y - 15, x + 16, y + 16) ? 1000000 : 0);
			if (d < edgeD) {
				edgeD = d;
				edgeBest = i;
			}
		}
		if (edgeBest >= 0)
			best = edgeBest;
		// Many rooms send Roger out from a marked patch of floor near the edge rather than the
		// edge itself, so finish every edge walk by heading on that way (the arrow key): the
		// game's own walking then takes him out where its exit really is, or stops him at a wall.
		_walkExit = exitDir;
	}
	if (best == s0 && !_walkExit) {
		debug(1, "VerbBar: no walk from (%d,%d): nowhere nearer (colours allowed %04x, illegal %04x)", start.x, start.y, allowed, illegal);
		_planBlocked = true;
		return false;
	}

	// the path, then only the corners: from each corner, go as far as a straight line stays clear
	Common::Array<Common::Point> cells;
	for (int i = best; i != -1; i = from[i])
		cells.insert_at(0, Common::Point(i % W, i / W));
	if (cells.size() == 1) // already at the edge: a click on the spot, then out
		cells.push_back(cells[0]);
	Common::Point at = start;
	uint i = 1;
	while (i < cells.size()) {
		uint far = i;
		for (uint j = i; j < cells.size(); j++)
			if (clearLine(at, cells[j]))
				far = j;
		at = cells[far];
		_walk.push_back(at);
		i = far + 1;
	}
	// A stand spot the plan stops just short of (planned with his widest cel, the spot fits him only as he
	// is): the last step is the game's own walk onto it.
	if (_walkAct && _walkNear.isEmpty() && at != target && ABS(at.x - target.x) <= 8 && ABS(at.y - target.y) <= 6) {
		_walk.push_back(target);
		at = target;
	}
	debug(1, "VerbBar: walk from (%d,%d) to (%d,%d): %d legs (horizon %d)%s", start.x, start.y, at.x, at.y, _walk.size(), horizon,
	      _walkExit ? ", then out of the room" : "");
	for (uint k = 0; k < _walk.size(); k++)
		debug(1, "VerbBar:   corner %d: (%d,%d)", k, _walk[k].x, _walk[k].y);
	_walkLastPos = start;
	_walkLastMove = g_system->getMillis();
	return !_walk.empty();
}

void VerbBar::sendWalkClick(const Common::Point &screenPos) {
	const Common::Point hi(screenPos.x * kScale + kScale / 2, screenPos.y * kScale + kScale / 2);
	for (int k = 0; k < 2; k++) {
		_synthHi.push_back(hi);
		_synthLow.push_back(screenPos);
	}
	Common::Event ev;
	ev.mouse = hi * (int)HiResSprites::kOut; // as the backend gives them
	ev.type = Common::EVENT_LBUTTONDOWN;
	g_system->getEventManager()->pushEvent(ev);
	ev.type = Common::EVENT_LBUTTONUP;
	g_system->getEventManager()->pushEvent(ev);
}

void VerbBar::followWalk() {
	if (_walk.empty() || _walkLeg >= _walk.size())
		return;
	if (g_sci->getEngineState()->currentRoomNumber() != _walkRoom) {
		// he left the room (the walk took him out, or the game did): that walk is over
		_walk.clear();
		_walkExit = 0;
		_actAfterWalk.clear();
		return;
	}
	Common::Point p;
	if (!egoPos(p)) {
		_walk.clear();
		_actAfterWalk.clear();
		return;
	}
	const uint32 now = g_system->getMillis();
	if (p != _walkLastPos) {
		_walkLastPos = p;
		_walkLastMove = now;
	}
	const Common::Point &corner = _walk[_walkLeg];
	if (ABS(p.x - corner.x) <= 3 && ABS(p.y - corner.y) <= 2) {
		// on to the next corner he isn't already standing on
		do
			_walkLeg++;
		while (_walkLeg + 1 < _walk.size() && ABS(p.x - _walk[_walkLeg].x) <= 3 && ABS(p.y - _walk[_walkLeg].y) <= 2);
		if (_walkLeg >= _walk.size()) {
			if (!_actAfterWalk.empty())
				finishWalk(true);
			else
				walkOut();
			return;
		}
		sendWalkClick(Common::Point(_walk[_walkLeg].x + _picLeft, _walk[_walkLeg].y + _picTop));
		_walkLastMove = now;
	} else if (now - _walkLastMove > 1000) {
		// Stopped short: something the control map doesn't show is in the way. Remember the
		// spot he couldn't step into, and plan again from where he stands (a few times).
		if (_walkReplans < 3) {
			const int sx = corner.x > p.x ? 1 : corner.x < p.x ? -1 : 0;
			const int sy = corner.y > p.y ? 1 : corner.y < p.y ? -1 : 0;
			const Common::Point ahead(p.x + sx * 4, p.y + sy * 3);
			_learned.push_back(Common::Rect(ahead.x - 3, ahead.y - 2, ahead.x + 4, ahead.y + 3));
			_walkReplans++;
			debug(1, "VerbBar: Roger stuck at (%d,%d) going to (%d,%d); planning round it", p.x, p.y, corner.x, corner.y);
			const int exitWanted = _walkExit;
			if (planWalk(_walkTarget)) {
				_walkExit = _actAfterWalk.empty() ? exitWanted : 0;
				sendWalkClick(Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop));
				return;
			}
			if (_planStraight && !exitWanted) { // now a straight walk: let the game take him there
				walkStraight(_walkTarget);
				return;
			}
		}
		// an exit walk that stalled for good (or the game's own edge held him): carry on out
		// that way with the game's walking
		if (_walkExit) {
			walkOut();
			return;
		}
		debug(1, "VerbBar: Roger stopped at (%d,%d), short of (%d,%d); walk given up", p.x, p.y, corner.x, corner.y);
		finishWalk(false);
	}
}

void VerbBar::walkOut() {
	_walk.clear();
	if (!_walkExit)
		return;
	// at the edge: keep walking that way (the arrow key), and the game takes him out
	static const Common::KeyCode keys[] = { Common::KEYCODE_INVALID, Common::KEYCODE_LEFT,
		Common::KEYCODE_RIGHT, Common::KEYCODE_DOWN, Common::KEYCODE_UP };
	Common::Event ev;
	ev.type = Common::EVENT_KEYDOWN;
	ev.kbd = Common::KeyState(keys[_walkExit]);
	g_system->getEventManager()->pushEvent(ev);
	ev.type = Common::EVENT_KEYUP;
	g_system->getEventManager()->pushEvent(ev);
	debug(1, "VerbBar: at the edge, walking out (direction %d)", _walkExit);
	_outDir = _walkExit;
	_outRoom = g_sci->getEngineState()->currentRoomNumber();
	_outAt = g_system->getMillis();
	_outNewRoomAt = 0;
	_walkExit = 0;
}

bool VerbBar::filterEvent(const Common::Event &ev, Common::Point &lowPos) {
	if (_silent && ev.type == Common::EVENT_KEYDOWN && ev.kbd.keycode == Common::KEYCODE_RETURN)
		_enterSeen = true; // our sentence is complete; the input line closes next
	const bool down = ev.type == Common::EVENT_LBUTTONDOWN || ev.type == Common::EVENT_RBUTTONDOWN;
	const bool up = ev.type == Common::EVENT_LBUTTONUP || ev.type == Common::EVENT_RBUTTONUP;
	if (!down && !up)
		return false;
	if (!_synthHi.empty() && ev.mouse == _synthHi[0]) {
		// the next leg of a walk: the game gets it as a click on that corner
		lowPos = _synthLow[0];
		_synthHi.remove_at(0);
		_synthLow.remove_at(0);
		return false;
	}
	if (up) {
		const bool swallow = _swallowUp;
		_swallowUp = false;
		return swallow;
	}
	_pendingType.clear(); // a new click calls off a sentence still waiting to be said
	// the room's control pad (the grabber's Left / Right / Grab)
	if (ev.type == Common::EVENT_LBUTTONDOWN && !_menuShown && !_panelShown && !(_barShown && _barHi.contains(ev.mouse)) &&
	    clickPad(ev.mouse)) {
		_swallowUp = true;
		return true;
	}
	// a button on a keyboard-worked screen (the ship's computer): any verb presses its key, even while
	// the room has taken the parser away
	if (ev.type == Common::EVENT_LBUTTONDOWN && !_menuShown && !_panelShown && !gameModal() &&
	    !(_barShown && _barHi.contains(ev.mouse)) &&
	    (pressKeyBox(Common::Point(ev.mouse.x / kScale, ev.mouse.y / kScale)) ||
	     pressKeyActor(Common::Point(ev.mouse.x / kScale, ev.mouse.y / kScale)))) {
		_swallowUp = true;
		return true;
	}
	if (!active()) {
		if (_panelShown)
			closeInventory();
		return false;
	}
	const Common::Point hi = ev.mouse;
	if (_menuShown) {
		clickMenu(hi);
		_swallowUp = true;
		return true;
	}
	if (_panelShown) {
		clickPanel(hi);
		_swallowUp = true;
		return true;
	}
	if (ev.type == Common::EVENT_RBUTTONDOWN) {
		// as in SQ4, the right button steps through the verbs
		Verb next = (Verb)(_verb + 1);
		if (next == kItem && _current < 0)
			next = kWalk;
		if (next > kItem)
			next = kWalk;
		setVerb(next);
		_swallowUp = true;
		return true;
	}
	if (_barShown && _barHi.contains(hi)) {
		clickBar(hi);
		_swallowUp = true;
		return true;
	}
	if ((_verb == kWalk || (_verb == kItem && _current >= 0)) && ev.type == Common::EVENT_LBUTTONDOWN &&
	    doorClick(Common::Point(hi.x / kScale, hi.y / kScale), _verb == kItem)) {
		_swallowUp = true;
		return true;
	}
	if (_doorRoom != 0xffff && ev.type == Common::EVENT_LBUTTONDOWN)
		_doorRoom = 0xffff; // any other click calls off a door being waited for
	if ((_verb == kWalk || _verb == kTake || _verb == kTalk) && ev.type == Common::EVENT_LBUTTONDOWN &&
	    goThrough(Common::Point(hi.x / kScale, hi.y / kScale))) {
		_swallowUp = true;
		return true;
	}
	if (_verb == kWalk) {
		// the game's own click-to-walk, sent round obstacles when it would get stuck
		const Common::Point low(hi.x / kScale, hi.y / kScale);
		_walkReplans = 0;
		_actAfterWalk.clear(); // a walk click calls off an action waiting for a walk
		_walkAct = false;
		_walkNear = Common::Rect();
		if (ev.type == Common::EVENT_LBUTTONDOWN && planWalk(low))
			lowPos = Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop);
		else if (ev.type == Common::EVENT_LBUTTONDOWN && _planBlocked) {
			// he is as near as he safely gets (the game's own walk would take him over a cliff edge)
			_swallowUp = true;
			return true;
		}
		return false;
	}
	_walk.clear();
	clickRoom(Common::Point(hi.x / kScale, hi.y / kScale));
	_swallowUp = true;
	return true;
}

void VerbBar::draw(uint32 *hires, int pitch, const Graphics::PixelFormat &fmt, const Common::Rect &clipHi) const {
	const Image *img = nullptr;
	Common::Rect at;
	// the Alt labels first, so the bar and windows stay on top
	const int nHints = _hintsShown ? (int)_hints.size() : 0;
	for (int p = 0; p < nHints + 4; p++) {
		const int pass = p - nHints - 1; // the control pad (-1) under the bar and windows
		if (p < nHints) {
			img = &_hints[p].img;
			at = _hints[p].at;
		} else if (pass == -1 && _padShown && !padFineShown() && !_padNow.rgba.empty()) {
			img = &_padNow;
			at = _padHi;
		} else if (pass == 0 && barOnScreen() && !_barKlein) {
			img = &_barNow;
			at = _barHi;
			at.translate(0, _barY);
		} else if (pass == 1 && _panelShown) {
			img = &_panelNow;
			at = _panelHi;
		} else if (pass == 2 && _menuShown) {
			img = &_menuNow;
			at = _menuHi;
		} else {
			continue;
		}
		if (!at.intersects(clipHi))
			continue;
		Common::Rect r(at);
		r.clip(clipHi);
		for (int y = r.top; y < r.bottom; y++) {
			const byte *s = &img->rgba[((y - at.top) * img->w + (r.left - at.left)) * 4];
			uint32 *d = hires + y * pitch + r.left;
			for (int x = r.left; x < r.right; x++, s += 4, d++) {
				if (s[3] == 255) {
					*d = fmt.RGBToColor(s[0], s[1], s[2]);
				} else if (s[3]) {
					byte cr, cg, cb;
					fmt.colorToRGB(*d, cr, cg, cb);
					*d = fmt.RGBToColor((s[0] * s[3] + cr * (255 - s[3])) / 255, (s[1] * s[3] + cg * (255 - s[3])) / 255,
					                    (s[2] * s[3] + cb * (255 - s[3])) / 255);
				}
			}
		}
	}
}

void VerbBar::drawFine(uint32 *out, int pitch, const Graphics::PixelFormat &fmt, const Common::Rect &clip) const {
	if (padFineShown())
		drawFineImage(_padFine, _padHi.left, _padHi.top, out, pitch, fmt, clip);
	if (_barKlein && barOnScreen())
		drawFineImage(_barFine, _barHi.left, _barHi.top + _barY, out, pitch, fmt, clip);
}

void VerbBar::drawFineImage(const Image &img, int left, int top, uint32 *out, int pitch, const Graphics::PixelFormat &fmt,
                            const Common::Rect &clip) {
	const int O = HiResSprites::kOut;
	const Common::Rect at(left * O, top * O, left * O + img.w, top * O + img.h);
	if (!at.intersects(clip))
		return;
	Common::Rect r(at);
	r.clip(clip);
	for (int y = r.top; y < r.bottom; y++) {
		const byte *s = &img.rgba[((y - at.top) * img.w + (r.left - at.left)) * 4];
		uint32 *d = out + y * pitch + r.left;
		for (int x = r.left; x < r.right; x++, s += 4, d++) {
			if (!s[3])
				continue;
			byte cr, cg, cb;
			fmt.colorToRGB(*d, cr, cg, cb);
			*d = fmt.RGBToColor((s[0] * s[3] + cr * (255 - s[3])) / 255, (s[1] * s[3] + cg * (255 - s[3])) / 255,
			                    (s[2] * s[3] + cb * (255 - s[3])) / 255);
		}
	}
}

} // End of namespace Sci
