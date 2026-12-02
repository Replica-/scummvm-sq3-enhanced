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

#ifndef SCI_GRAPHICS_VERBBAR_H
#define SCI_GRAPHICS_VERBBAR_H

#include "common/array.h"
#include "common/events.h"
#include "common/rect.h"
#include "common/str.h"
#include "graphics/pixelformat.h"

#include "sci/engine/vm_types.h"

namespace Sci {

class Script;

/**
 * An SQ4-style icon bar for the SCI0 parser games, drawn by the 4x hi-res driver.
 *
 * The bar slides in when the mouse reaches the top of the screen. Choosing a verb (walk, look, take,
 * talk, smell) changes the cursor; a click in the room with that verb types the matching parser
 * sentence ("look at pod", "smell", ...) and presses Enter. Walk clicks go to the game untouched
 * (its own click-to-walk). The noun comes from the actor under the cursor, else from the room's
 * hotspot list (<hires dir>/rooms/room_NNN.txt: "left top right bottom noun", screen coordinates),
 * else the verb is sent on its own. The inventory button opens a window of the items Roger carries;
 * picking one makes it the current item, which is then used on what is clicked.
 *
 * Art comes from <hires dir>/ui (made by hires-tools/make_verb_ui.py); without it there is no bar.
 * The bar keeps out of the way while a dialog or the menu is up, and while the game takes input away.
 */
class VerbBar {
public:
	enum Verb { kWalk, kLook, kTake, kTalk, kSmell, kItem, kInventory, kOptions, kSlotCount };

	struct Image {
		int w = 0, h = 0;
		Common::Array<byte> rgba;
		bool empty() const { return rgba.empty(); }
	};
	struct Cursor {
		Image img;
		int hotX = 0, hotY = 0;
	};

	static VerbBar *create(const Common::String &hiresDir);
	~VerbBar();

	// --- driver side (4x screen coordinates) ---
	/** Mouse position each game cycle; may show/hide the bar. */
	void mouseAt(const Common::Point &hi);
	/** A low-res rect that needs redrawing because the overlay changed; false when none. */
	bool takeDirty(Common::Rect &low);
	/** Draw the bar / inventory window over the composed 4x frame, inside clipHi. */
	void draw(uint32 *hires, int pitch, const Graphics::PixelFormat &fmt, const Common::Rect &clipHi) const;
	/** The cursor to show, or nullptr for the game's own. Changes when the result pointer changes. */
	const Cursor *wantedCursor() const;

	// --- event side ---
	/**
	 * A ScummVM mouse event before the game sees it; true when the bar used it up. When it lets
	 * the event through, it may move where the game sees the click (lowPos, screen pixels):
	 * a walk click goes to the first corner of a path round the obstacles.
	 */
	bool filterEvent(const Common::Event &ev, Common::Point &lowPos);
	/** The menu bar is open: hands off. */
	void setSuspended(bool s) { _suspended = s; }

	/**
	 * Test runs: where on the 4x screen the "Do what?" row with this text is (false, and the
	 * rows logged, when the window isn't up or has no such row).
	 */
	bool menuRowAt(const Common::String &text, Common::Point &hi) const;

	/**
	 * True while a sentence from a verb click is going through the game's input line: the driver
	 * holds back drawing so the line never shows, only the game's answer. Ends when the line closes
	 * after the Enter (or after a second, whatever happens).
	 */
	bool silent() const;
	/** A game window was closed (GfxPorts::removeWindow). */
	void windowClosed();

private:
	VerbBar() {}
	bool load(const Common::String &dir);
	bool active() const;
	bool gameModal() const;
	void markDirty(const Common::Rect &low);
	void setVerb(Verb v);
	void openInventory();
	void closeInventory();
	void buildBar();
	void buildPanel();
	void clickRoom(const Common::Point &low);
	void clickBar(const Common::Point &hi);
	void clickPanel(const Common::Point &hi);
	Common::String nounAt(const Common::Point &low, reg_t *actor) const;
	bool isWord(const Common::String &w) const;
	Common::String nounFromName(const Common::String &name) const;
	void type(const Common::String &sentence);
	reg_t ego() const;
	Image iconFor(reg_t item, int maxW, int maxH) const;

	// --- the sentences the room's scripts understand (their Said patterns) ---
	struct Phrase {
		Common::String verb, dobj, iobj; // first word of each part ('' = none)
		Common::Array<uint16> verbGroups; // every word group the verb may be
		Common::Array<uint16> dobjGroups; // every word group the direct object may be
		Common::Array<uint16> iobjGroups;
		uint16 verbGroup = 0;
		int script = -1;
		Common::String text() const;
	};
	void readRoomPhrases();
	static void phrasesOf(Script *scr, Common::Array<Phrase> &out);
public:
	/** SCI_DUMP_PHRASES: every script's sentences to a TSV file (loads every script). */
	static void dumpAllPhrases(const Common::String &path);
private:
	/** Doing-sentences (not look/smell/talk) the room understands about these words; all of them when empty. */
	Common::Array<Common::String> actionsFor(const Common::Array<uint16> &groups, bool itemOnly,
	                                         const Common::String &word = Common::String()) const;
	Common::Array<uint16> groupsOf(const Common::String &word) const;
	void act(const Common::Array<Common::String> &choices, const Common::String &fallback);
	void openMenu(const Common::Array<Common::String> &choices);
	void buildMenu();
	void clickMenu(const Common::Point &hi);
	Common::Array<Phrase> _phrases;
	uint16 _phrasesRoom = 0xffff;

	// the "Do what?" pop-up
	bool _menuShown = false;
	Common::Array<Common::String> _menuItems;
	Common::Array<Common::Rect> _menuRows; // inside the menu image
	Image _menuNow;
	Common::Rect _menuHi;

	// --- walking round obstacles ---
	/** Plan a walk for Roger to the screen point; false when the game should just get the click. */
	bool planWalk(const Common::Point &screenTarget);
	/** Each cycle while a walk is under way: start the next leg when Roger reaches a corner. */
	void followWalk();
	void sendWalkClick(const Common::Point &screenPos);
	void walkOut();
	bool egoPos(Common::Point &local) const;

	Common::Array<Common::Point> _walk; // corners still to reach, picture-local coordinates
	uint _walkLeg = 0;
	int _walkExit = 0;                   // after the last corner, walk out this way (1 W, 2 E, 3 S, 4 N)
	Common::Point _walkTarget;           // where the walk was asked to go (screen pixels)
	int _walkReplans = 0;
	Common::Array<Common::Rect> _learned; // spots in this room where Roger was stopped unexpectedly
	uint16 _learnedRoom = 0xffff;
	Common::Point _walkLastPos;
	uint32 _walkLastMove = 0;
	int _synthPending = 0;               // our own clicks still in the event queue
	Common::Point _synthHi, _synthLow;   // where they are (4x / screen pixels)
	int _picTop = 10, _picLeft = 0;      // the picture port's place on screen

	Common::String _dir;
	Image _bar, _barDown, _barNow, _panelBg, _panelNow;
	Cursor _cursors[kSlotCount];
	Cursor _itemCursor;
	Common::Rect _panelArea, _panelLook, _panelOk; // inside the panel image
	Common::Rect _barHi, _panelHi;                  // where they sit on the 4x screen

	Verb _verb = kWalk;
	bool _barShown = false;
	bool _panelShown = false;
	bool _overBar = false;
	bool _suspended = false;
	bool _swallowUp = false;
	mutable bool _silent = false;
	bool _enterSeen = false;
	uint32 _silentSince = 0;
	Common::Rect _dirty;

	struct Item {
		reg_t obj;
		Common::String name, noun;
		Image icon;
		Common::Rect cellHi; // inside the panel image
	};
	Common::Array<Item> _items;
	int _picked = -1;  // highlighted in the window
	int _current = -1; // the current item (shown in the bar's well)
	reg_t _currentObj;
	Common::String _currentNoun;
	Image _currentIcon;

	mutable reg_t _userObj;
	mutable bool _userLooked = false;
};

extern VerbBar *g_verbBar;

} // End of namespace Sci

#endif // SCI_GRAPHICS_VERBBAR_H
