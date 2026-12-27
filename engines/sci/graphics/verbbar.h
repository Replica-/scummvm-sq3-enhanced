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
 * Art comes from <hires dir>/ui (made by hires-tools/make_verb_ui.py); without it there is no bar. The klein set
 * has its own bar at the screen's resolution (klein/ui/bar.png, bar_down.png, bar_over.png: klein_bar.py).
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
	/** What has a picture at the screen's own resolution (kOut x the 4x one): the painted control pad. */
	void drawFine(uint32 *out, int pitch, const Graphics::PixelFormat &fmt, const Common::Rect &clip) const;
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
	void windowOpened();
	/** The text of a box the game draws (a message): "Get closer" after an action walks him nearer and retries. */
	void gameText(const char *text);
	/** What the player knows (sentences done, messages heard), kept beside a saved game in <save>.verbs. */
	void saveKnowledge(const Common::String &saveName) const;
	void loadKnowledge(const Common::String &saveName);
	void logThings();
	uint32 _windowOpenedAt = 0;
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
	/** An actor's noun: the room file's "actor OBJECT LOOP words" line for it, else from its object name. */
	Common::String actorNoun(const struct AnimateEntry &a) const;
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
	/** Test runs: pick a carried item (by noun or object name) as if chosen in the bag. */
	bool testPickItem(const Common::String &noun);
	/** Test runs: choose a verb (walk, look, hand, talk, smell) as if its button were clicked. */
	void testVerb(const Common::String &name);
	/** Test runs: show the Alt labels as if Alt were held. */
	void forceHints(bool on) { _forceHints = on; }
private:
	/** Doing-sentences (not look/smell/talk) the room understands about these words; all of them when empty. */
	Common::Array<Common::String> actionsFor(const Common::Array<uint16> &groups, bool itemOnly,
	                                         const Common::String &word = Common::String()) const;
	Common::Array<uint16> groupsOf(const Common::String &word) const;
	/** The sentences a click may mean, best first: the hand on a thing (no item), or an item on a thing
	 *  (or on nothing); empty when the room has none. */
	Common::Array<Common::String> rankedActions(const Common::String &noun, const Common::String &item) const;
	/** The best of those, or the next one when the same thing is clicked again soon after. */
	Common::String nextAction(const Common::String &noun, const Common::String &item);
	/** Walk to the clicked thing, then say the sentence there (straight away when he is close). */
	void actThere(const Common::String &sentence, const Common::Point &low, reg_t actor, const Common::String &noun);
	void walkStraight(const Common::Point &screenTarget);
	/** A small actor (ScumSoft's waste baskets): the picture-local spot right beside it and the loop that faces it. */
	bool besideSmall(reg_t actor, Common::Point &spot, int &faceLoop) const;
	/** The walk for an action is over: turn him to face the thing (_faceLoop), if there is one. */
	void faceNow();
	int _faceLoop = -1;
	void finishWalk(bool arrived);
	Common::String _actAfterWalk;        // said when the walk ends
	Common::String _pendingType;         // said once the game takes input again, from _pendingAt on
	uint32 _pendingAt = 0;
	bool _planStraight = false;          // planWalk found a straight walk is enough
	bool _planBlocked = false;           // planWalk found no safe way nearer the click
	bool _planNoExit = false;            // planWalk: the target is a stand spot, never an exit walk
	bool _walkStandSpot = false;         // ... to a stand spot from the room file (it may cross marked ground)
	bool _walkAct = false;               // the walk is for an action: never an exit, never onto marked ground
	Common::Rect _walkNear;              // an action's thing (picture-local): end inside it if he can
	Common::String _repeatKey;
	Common::String _lastSelf;            // the last thing the hand on Roger himself said, and where
	uint16 _lastSelfRoom = 0xffff;
	uint32 _repeatTime = 0;
	uint _repeatIndex = 0;
	/** A room's verb boxes (screen pixels and their noun). */
	struct Box { Common::Rect r; Common::String noun; Common::Point stand = Common::Point(-1, -1); bool overRoger = false; bool bang = false;
	             int way = 0; /* "go=north" etc.: a way in; the walk or hand goes there and on that way (1 W, 2 E, 3 S, 4 N) */ };
	/** A walk or hand click on a way-in box: walk to it and on through; false when there is none there. */
	bool goThrough(const Common::Point &low);
	Common::Array<Box> roomBoxes(uint16 room, bool keys = false) const;
	/** The room file has a line that is just this word ("plain": no walk planning there). */
	bool roomFlag(uint16 room, const char *flag) const;
	/** A click on a "key:X" box of the room presses that key; false when there is none there. */
	bool pressKeyBox(const Common::Point &low);
	bool pressKeyActor(const Common::Point &low);
	/**
	 * A room file line "door OBJECT LOOP CEL KEY left top right bottom": a walk click in the box
	 * walks Roger on (the up arrow) and presses KEY on the cycle the OBJECT prop shows LOOP/CEL (ScumSoft's
	 * hallway: a door stands beside him for a moment only, and opens when he steps sideways then).
	 * When Roger already stands in the box, KEY goes at once. False when the click is in no such box.
	 * "... unless OBJECT": not a door that OBJECT stands by (in the box): the locked one's scanner.
	 * "lockeddoor OBJECT LOOP CEL KEY left top right bottom WITHOBJ NOUN": an item click in the box waits
	 * for the door WITHOBJ stands by, turns him to it (KEY) and says the item's sentence for NOUN there.
	 */
	bool doorClick(const Common::Point &low, bool withItem);
	void watchDoor();
	static bool keyFor(const Common::String &key, Common::KeyState &ks);
	static void pushKey(const Common::KeyState &ks);
	bool doorLocked(const Common::String &unless, const Common::Rect &box) const;
	Common::String _doorObj, _doorUnless, _doorSentence;
	bool _doorLocked = false;
	Common::Rect _doorBox;
	int _doorLoop = -1, _doorCel = -1;
	Common::KeyState _doorKey;
	uint16 _doorRoom = 0xffff;
	uint32 _doorAt = 0;
	static bool isScenery(const Common::String &noun);
	/** Alt held: a label on everything the verbs can name. */
	struct Hint { Image img; Common::Rect at; };
	Common::Array<Hint> _hints;
	bool _hintsShown = false;
	bool _forceHints = false;
	uint32 _hintsBuilt = 0;
	void buildHints();
	void act(const Common::Array<Common::String> &choices, const Common::String &fallback);
	void openMenu(const Common::Array<Common::String> &choices);
	void buildMenu();
	void clickMenu(const Common::Point &hi);
	Common::Array<Phrase> _phrases;
	uint16 _phrasesRoom = 0xffff;

	// a room's control pad (room file "pad Label=key:X|say:TEXT ..."): buttons in the top left corner
	// for a machine Roger works (the grabber, room 13)
	struct PadButton { Common::String label, action; Common::Rect hi; Common::Point c; int radius = 0; bool labelled = true; };
	Common::Array<PadButton> _pad;
	uint16 _padRoom = 0xffff;
	Common::Array<int> _padEgoViews; // "when:view=22,23": only while Roger shows one of these
	Image _padNow;
	Common::Rect _padHi;
	bool _padShown = false;
	Common::String _padTitle; // "title:Grabber_controls"
	int _padPlace = 0;        // "place:bottom" 1, "place:bottomright" 2; else top left
	float _padSize = 1;       // "size:0.7"
	int _padLit = -1;       // the button drawn pressed in, for a moment after a click
	uint32 _padLitAt = 0;
	Image _padFine;         // the klein art's painted pad, kOut x the size (empty: _padNow is drawn)
	bool _padKlein = false; // the art set the pad was drawn for
	bool padFineShown() const { return _padShown && !_padFine.empty() && !(barOnScreen() && _barHi.intersects(_padHi)); }
	void paintedPad(int lit);
	void buildPad(uint16 room);
	void drawPad(int lit);
	bool clickPad(const Common::Point &hi);

	// the last action said after a walk, kept to try once more from right by the thing when the game
	// answers that he is too far away ("Get closer", "Not from here")
	Common::String _lastActSentence, _lastActNoun;
	Common::Point _lastActLow;
	reg_t _lastActActor;
	uint32 _lastActAt = 0;
	bool _lastActRetried = false;
	bool _retryWanted = false;
	bool _retryEnterSent = false;
	bool _tight = false; // this walk goes right up to the thing (the retry)

	// what the player knows to do, so a click with several sentences can offer them: every sentence said
	// (by the bar or typed), and every game message as the word groups in it (a sentence is known when one
	// message held both its verb and its object: "you could climb the ladder")
	Common::Array<Common::String> _doneSentences;
	Common::Array<Common::String> _heardText;
	Common::Array<Common::Array<uint16> > _heard;
	bool knowsSentence(const Common::String &sentence) const;
	void rememberHeard(const Common::String &text);
	/** The best sentence, then the others the player knows; a "Do what?" window when more than one. */
	bool offerChoices(const Common::String &nouns, const Common::String &item, const Common::String &best,
	                  const Common::Point &low, reg_t actor, const Common::String &noun);
	bool _menuAct = false; // the window's choice is said where the click was (walking there first)
	Common::Point _menuLow;
	reg_t _menuActor;
	Common::String _menuNoun;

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
	// a walk out by the arrow key goes on in the next room (off Ortega's cliffs): stopped there
	int _outDir = 0;
	uint16 _outRoom = 0xffff;
	uint32 _outAt = 0, _outNewRoomAt = 0;
	void stopAfterExit();
	uint16 _walkRoom = 0xffff;           // the room the walk was planned in
	Common::Point _walkTarget;           // where the walk was asked to go (screen pixels)
	int _walkReplans = 0;
	Common::Array<Common::Rect> _learned; // spots in this room where Roger was stopped unexpectedly
	uint16 _learnedRoom = 0xffff;
	Common::Point _walkLastPos;
	uint32 _walkLastMove = 0;
	// our own clicks still in the event queue (down and up each): where they are, 4x and screen pixels
	Common::Array<Common::Point> _synthHi, _synthLow;
	int _picTop = 10, _picLeft = 0;      // the picture port's place on screen

	Common::String _dir;
	Image _bar, _barDown, _barNow, _panelBg, _panelNow;
	Cursor _cursors[kSlotCount];
	Cursor _itemCursor;
	Common::Rect _panelArea, _panelLook, _panelOk; // inside the panel image
	Common::Rect _barHi, _panelHi;                  // where they sit on the 4x screen

	// the klein set's bar at the screen's resolution: at rest, buttons pressed in, buttons lit under the mouse
	Image _barFineArt[3], _barFine;
	bool _barKlein = false;  // _barFine is what shows (else _barNow)
	int _barHover = -1;      // the button under the mouse
	int _barY = -1000;       // where the bar's top is while it slides in or out (4x pixels, 0 = all the way in)
	uint32 _barMoved = 0;
	bool barOnScreen() const { return _barY > -_barHi.height(); }
	void loadFineBar();
	static void drawFineImage(const Image &img, int left, int top, uint32 *out, int pitch, const Graphics::PixelFormat &fmt,
	                          const Common::Rect &clip);
	void slideBar();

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
/** A saved game was restored: the bar takes back what the player knew then (later, if it isn't made yet). */
void verbBarRestored(const Common::String &saveName);

} // End of namespace Sci

#endif // SCI_GRAPHICS_VERBBAR_H
