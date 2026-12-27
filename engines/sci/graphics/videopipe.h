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

#ifndef SCI_GRAPHICS_VIDEOPIPE_H
#define SCI_GRAPHICS_VIDEOPIPE_H

#include "common/scummsys.h"

namespace Sci {

/** A pipe into another program's standard input, started without a window (test-run video recording). */
struct VideoPipe;

VideoPipe *videoPipeOpen(const char *commandLine);
bool videoPipeWrite(VideoPipe *pipe, const void *data, uint32 size);
/** Closes the pipe and waits (up to a minute) for the program to finish. */
void videoPipeClose(VideoPipe *pipe);

} // End of namespace Sci

#endif // SCI_GRAPHICS_VIDEOPIPE_H
