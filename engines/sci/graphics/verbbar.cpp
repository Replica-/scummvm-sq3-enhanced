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
#include "common/system.h"
#include "graphics/font.h"
#include "graphics/fontman.h"
#include "graphics/surface.h"
#include "image/png.h"

#include "sci/sci.h"
#include "sci/engine/kernel.h"
#include "sci/engine/selector.h"
#include "sci/engine/seg_manager.h"
#include "sci/engine/state.h"
#include "sci/engine/vm.h"
#include "sci/graphics/animate.h"
#include "sci/graphics/cache.h"
#include "sci/graphics/palette16.h"
#include "sci/graphics/ports.h"
#include "sci/graphics/screen.h"
#include "sci/graphics/verbbar.h"
#include "sci/graphics/view.h"
#include "sci/parser/vocabulary.h"

namespace Sci {

VerbBar *g_verbBar = nullptr;

static const int kScale = 4;
static const int kBarLowH = 24;     // the bar covers the top 24 rows (96 at 4x)
static const int kShowBelowHi = 40; // the mouse in the status line (top 10 rows) brings it in
static const int kSlotW = 160;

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
static void drawText(VerbBar::Image &img, const Common::String &text, const Common::Rect &r, byte cr, byte cg, byte cb) {
	const Graphics::Font *font = FontMan.getFontByUsage(Graphics::FontManager::kBigGUIFont);
	if (!font || text.empty())
		return;
	const int k = 2;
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
	return bar;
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
	const int px = (320 * kScale - _panelBg.w) / 2, py = (200 * kScale - _panelBg.h) / 2;
	_panelHi = Common::Rect(px, py, px + _panelBg.w, py + _panelBg.h);
	buildBar();
	debug(1, "VerbBar: loaded from %s", ui.c_str());
	return true;
}

bool VerbBar::gameModal() const {
	return g_sci->_gfxPorts && g_sci->_gfxPorts->hasOpenWindows();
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

void VerbBar::mouseAt(const Common::Point &hi) {
	const bool act = active();
	bool show = _barShown;
	if (!act || _panelShown)
		show = false;
	else if (hi.y < kShowBelowHi)
		show = true;
	else if (hi.y >= _barHi.bottom)
		show = false;
	if (show != _barShown) {
		_barShown = show;
		markDirty(Common::Rect(0, 0, 320, kBarLowH));
	}
	_overBar = _barShown && _barHi.contains(hi);
	if (act)
		followWalk();
	if (_panelShown && !act && !_suspended) // a dialog came up over the window: let it be
		closeInventory();
}

const VerbBar::Cursor *VerbBar::wantedCursor() const {
	if (!active() || _overBar || _panelShown)
		return nullptr;
	if (_verb == kItem && _current >= 0)
		return _itemCursor.img.empty() ? nullptr : &_itemCursor;
	if (_verb <= kSmell && !_cursors[_verb].img.empty())
		return &_cursors[_verb];
	return nullptr;
}

void VerbBar::buildBar() {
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
	// 1. an actor under the cursor (the last one drawn wins: it is in front)
	if (g_sci->_gfxAnimate) {
		const AnimateList &cast = g_sci->_gfxAnimate->lastCast();
		for (AnimateList::const_iterator it = cast.begin(); it != cast.end(); ++it) {
			if (!it->celRect.contains(low) || it->object.isNull())
				continue;
			Common::String noun;
			if (it->object == ego())
				noun = "self";
			else
				noun = nounFromName(segMan->getObjectName(it->object));
			if (!noun.empty())
				*actor = it->object;
			debug(1, "VerbBar: actor %s at (%d,%d) -> '%s'", segMan->getObjectName(it->object), low.x, low.y, noun.c_str());
			if (!noun.empty()) {
				// keep looking: something drawn later may be in front
				Common::String later;
				reg_t laterObj;
				for (AnimateList::const_iterator jt = it; ++jt != cast.end();) {
					if (jt->celRect.contains(low) && !jt->object.isNull()) {
						laterObj = jt->object;
						later = laterObj == ego() ? Common::String("self") : nounFromName(segMan->getObjectName(laterObj));
						if (!later.empty()) {
							*actor = laterObj;
							noun = later;
						}
					}
				}
				return noun;
			}
		}
	}
	// 2. the room's hotspots
	const uint16 room = s->currentRoomNumber();
	Common::File f;
	Common::FSNode node{Common::Path(Common::String::format("%s/rooms/room_%03d.txt", _dir.c_str(), room))};
	if (node.exists() && f.open(node)) {
		Common::String best;
		int bestArea = 0x7fffffff;
		while (!f.eos()) {
			Common::String line = f.readLine();
			int a, b, c, d;
			char word[64];
			if (line.hasPrefix("#") || sscanf(line.c_str(), "%d %d %d %d %63s", &a, &b, &c, &d, word) != 5)
				continue;
			const Common::Rect r(a, b, c, d);
			if (r.contains(low) && r.width() * r.height() < bestArea) { // the smallest one is the most specific
				bestArea = r.width() * r.height();
				best = word;
			}
		}
		if (!best.empty()) {
			debug(1, "VerbBar: room %d hotspot at (%d,%d) -> '%s'", room, low.x, low.y, best.c_str());
			return best;
		}
	}
	debug(1, "VerbBar: nothing named at (%d,%d) in room %d", low.x, low.y, room);
	return Common::String();
}

bool VerbBar::silent() const {
	if (_silent && g_system->getMillis() - _silentSince > 1000) {
		debug(1, "VerbBar: input line still open after a second; showing the screen again");
		_silent = false;
	}
	return _silent;
}

void VerbBar::windowClosed() {
	if (_silent && _enterSeen) {
		_silent = false;
		debug(1, "VerbBar: sentence taken after %u ms", g_system->getMillis() - _silentSince);
	}
}

void VerbBar::type(const Common::String &sentence) {
	debug(1, "VerbBar: typing '%s'", sentence.c_str());
	_silent = true;
	_enterSeen = false;
	_silentSince = g_system->getMillis();
	Common::EventManager *em = g_system->getEventManager();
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

void VerbBar::clickRoom(const Common::Point &low) {
	reg_t actor;
	const Common::String noun = nounAt(low, &actor);
	Common::String text;
	switch (_verb) {
	case kLook:  text = noun.empty() ? "look" : "look at " + noun; break;
	case kTake:  text = noun.empty() ? "take" : "take " + noun; break;
	case kTalk:  text = noun.empty() ? "talk" : "talk to " + noun; break;
	case kSmell: text = noun.empty() ? "smell" : "smell " + noun; break;
	case kItem:
		if (_currentNoun.empty())
			return;
		if (noun.empty() || noun == "self")
			text = "use " + _currentNoun;
		else if (!actor.isNull())
			text = "give " + _currentNoun + " to " + noun;
		else
			text = "use " + _currentNoun + " on " + noun;
		break;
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
	if (!g_sci->_gfxScreen || !g_sci->_gfxPorts || !g_sci->_gfxPorts->_picWind || !g_sci->_gfxAnimate)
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
	if (!illegal)
		return false; // nothing stops Roger: the game walks him straight there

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

	// blocked control pixels, summed so any rectangle can be tested at once
	GfxScreen *scr = g_sci->_gfxScreen;
	Common::Array<int> sum((W + 1) * (H + 1), 0);
	for (int y = 0; y < H; y++)
		for (int x = 0; x < W; x++) {
			const int blocked = (illegal & (1 << scr->getControl(x + _picLeft, y + _picTop))) ? 1 : 0;
			sum[(y + 1) * (W + 1) + x + 1] = blocked + sum[y * (W + 1) + x + 1] + sum[(y + 1) * (W + 1) + x] - sum[y * (W + 1) + x];
		}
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
	if (target.x < 16)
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
	auto canStand = [&](int x, int y) {
		if (y <= horizon)
			return false;
		for (uint k = 0; k < _learned.size(); k++)
			if (_learned[k].contains(x, y))
				return false;
		const int x0 = CLIP(x + dl, 0, W), x1 = CLIP(x + dr, 0, W);
		const int y0 = CLIP(y + dt, 0, H), y1 = CLIP(y + db, 0, H);
		if (x0 >= x1 || y0 >= y1)
			return true;
		return sum[y1 * (W + 1) + x1] - sum[y0 * (W + 1) + x1] - sum[y1 * (W + 1) + x0] + sum[y0 * (W + 1) + x0] == 0;
	};
	auto clearLine = [&](const Common::Point &a, const Common::Point &b) {
		const int n = MAX(ABS(b.x - a.x), ABS(b.y - a.y)) * 2;
		for (int i = 1; i <= n; i++) {
			const int x = a.x + (b.x - a.x) * i / n, y = a.y + (b.y - a.y) * i / n;
			if (!canStand(x, y))
				return false;
		}
		return true;
	};

	if (exitDir == kNoExit && canStand(target.x, target.y) && clearLine(start, target))
		return false; // a straight walk: the game does that itself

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
	dist[s0] = 0;
	push(0, s0);
	static const int dx[8] = { 1, -1, 0, 0, 1, 1, -1, -1 }, dy[8] = { 0, 0, 1, -1, 1, -1, 1, -1 };
	static const float cost[8] = { 1, 1, 1, 1, 1.4142f, 1.4142f, 1.4142f, 1.4142f };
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
			const float nd = q.d + cost[k];
			if (nd < dist[ni]) {
				dist[ni] = nd;
				from[ni] = q.i;
				push(nd, ni);
			}
		}
	}

	// the reachable spot nearest the click (the click itself when Roger can get there)
	int best = -1;
	long bestD = 0x7fffffff;
	for (int i = 0; i < N; i++) {
		if (dist[i] > 1e29f)
			continue;
		const long ddx = i % W - target.x, ddy = i / W - target.y;
		const long d2 = ddx * ddx + ddy * ddy;
		if (d2 < bestD || (d2 == bestD && dist[i] < dist[best])) {
			bestD = d2;
			best = i;
		}
	}
	if (best < 0)
		return false;
	// The exit is only taken when Roger can reach that edge (else it is a wall, not a way out).
	// The way out may be further along the edge than the click: take the reachable edge spot
	// nearest the click.
	auto onEdge = [&](int i) {
		const int x = i % W, y = i / W;
		return (exitDir == kWest && x <= 3) || (exitDir == kEast && x >= W - 4) ||
		       (exitDir == kSouth && y >= H - 4) || (exitDir == kNorth && y <= horizon + 3);
	};
	if (exitDir != kNoExit) {
		int edgeBest = -1;
		long edgeD = 0x7fffffff;
		for (int i = 0; i < N; i++) {
			if (dist[i] > 1e29f || !onEdge(i))
				continue;
			const long ddx = i % W - target.x, ddy = i / W - target.y;
			if (ddx * ddx + ddy * ddy < edgeD) {
				edgeD = ddx * ddx + ddy * ddy;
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
	if (best == s0 && !_walkExit)
		return false;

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
	debug(1, "VerbBar: walk from (%d,%d) to (%d,%d): %d legs (horizon %d)%s", start.x, start.y, at.x, at.y, _walk.size(), horizon,
	      _walkExit ? ", then out of the room" : "");
	for (uint k = 0; k < _walk.size(); k++)
		debug(1, "VerbBar:   corner %d: (%d,%d)", k, _walk[k].x, _walk[k].y);
	_walkLastPos = start;
	_walkLastMove = g_system->getMillis();
	return !_walk.empty();
}

void VerbBar::sendWalkClick(const Common::Point &screenPos) {
	_synthLow = screenPos;
	_synthHi = Common::Point(screenPos.x * kScale + kScale / 2, screenPos.y * kScale + kScale / 2);
	Common::Event ev;
	ev.mouse = _synthHi;
	ev.type = Common::EVENT_LBUTTONDOWN;
	g_system->getEventManager()->pushEvent(ev);
	ev.type = Common::EVENT_LBUTTONUP;
	g_system->getEventManager()->pushEvent(ev);
	_synthPending += 2;
}

void VerbBar::followWalk() {
	if (_walk.empty() || _walkLeg >= _walk.size())
		return;
	Common::Point p;
	if (!egoPos(p)) {
		_walk.clear();
		return;
	}
	const uint32 now = g_system->getMillis();
	if (p != _walkLastPos) {
		_walkLastPos = p;
		_walkLastMove = now;
	}
	const Common::Point &corner = _walk[_walkLeg];
	if (ABS(p.x - corner.x) <= 3 && ABS(p.y - corner.y) <= 2) {
		if (++_walkLeg >= _walk.size()) {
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
				if (exitWanted)
					_walkExit = exitWanted;
				sendWalkClick(Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop));
				return;
			}
			if (_walk.empty() && !exitWanted) { // now a straight walk: let the game take him there
				sendWalkClick(_walkTarget);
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
		_walk.clear();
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
	_walkExit = 0;
}

bool VerbBar::filterEvent(const Common::Event &ev, Common::Point &lowPos) {
	if (_silent && ev.type == Common::EVENT_KEYDOWN && ev.kbd.keycode == Common::KEYCODE_RETURN)
		_enterSeen = true; // our sentence is complete; the input line closes next
	const bool down = ev.type == Common::EVENT_LBUTTONDOWN || ev.type == Common::EVENT_RBUTTONDOWN;
	const bool up = ev.type == Common::EVENT_LBUTTONUP || ev.type == Common::EVENT_RBUTTONUP;
	if (!down && !up)
		return false;
	if (_synthPending > 0 && ev.mouse == _synthHi) {
		// the next leg of a walk: the game gets it as a click on that corner
		_synthPending--;
		lowPos = _synthLow;
		return false;
	}
	if (up) {
		const bool swallow = _swallowUp;
		_swallowUp = false;
		return swallow;
	}
	if (!active()) {
		if (_panelShown)
			closeInventory();
		return false;
	}
	const Common::Point hi = ev.mouse;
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
	if (_verb == kWalk) {
		// the game's own click-to-walk, sent round obstacles when it would get stuck
		const Common::Point low(hi.x / kScale, hi.y / kScale);
		_walkReplans = 0;
		if (ev.type == Common::EVENT_LBUTTONDOWN && planWalk(low))
			lowPos = Common::Point(_walk[0].x + _picLeft, _walk[0].y + _picTop);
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
	for (int pass = 0; pass < 2; pass++) {
		if (pass == 0 && _barShown) {
			img = &_barNow;
			at = _barHi;
		} else if (pass == 1 && _panelShown) {
			img = &_panelNow;
			at = _panelHi;
		} else {
			continue;
		}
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

} // End of namespace Sci
