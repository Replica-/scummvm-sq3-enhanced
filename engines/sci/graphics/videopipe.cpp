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

// A pipe into another program's standard input (test runs record video by feeding frames to ffmpeg).
#define FORBIDDEN_SYMBOL_ALLOW_ALL

#include "sci/graphics/videopipe.h"

#ifdef WIN32
#include <windows.h>
#else
#include <stdio.h>
#endif

namespace Sci {

#ifdef WIN32

struct VideoPipe {
	HANDLE write = nullptr;
	PROCESS_INFORMATION proc = {};
};

VideoPipe *videoPipeOpen(const char *commandLine) {
	SECURITY_ATTRIBUTES sa = { sizeof(sa), nullptr, TRUE };
	HANDLE readEnd = nullptr, writeEnd = nullptr;
	if (!CreatePipe(&readEnd, &writeEnd, &sa, 1 << 22))
		return nullptr;
	SetHandleInformation(writeEnd, HANDLE_FLAG_INHERIT, 0); // only the child's end is inherited
	STARTUPINFOA si = {};
	si.cb = sizeof(si);
	si.dwFlags = STARTF_USESTDHANDLES;
	si.hStdInput = readEnd;
	si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
	si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
	VideoPipe *p = new VideoPipe();
	char *cmd = _strdup(commandLine);
	const BOOL ok = CreateProcessA(nullptr, cmd, nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &p->proc);
	free(cmd);
	CloseHandle(readEnd);
	if (!ok) {
		CloseHandle(writeEnd);
		delete p;
		return nullptr;
	}
	p->write = writeEnd;
	return p;
}

bool videoPipeWrite(VideoPipe *p, const void *data, uint32 size) {
	const char *d = (const char *)data;
	while (size) {
		DWORD done = 0;
		if (!WriteFile(p->write, d, size, &done, nullptr) || !done)
			return false;
		d += done;
		size -= done;
	}
	return true;
}

void videoPipeClose(VideoPipe *p) {
	if (!p)
		return;
	CloseHandle(p->write);
	WaitForSingleObject(p->proc.hProcess, 60000); // let it finish writing the file
	CloseHandle(p->proc.hProcess);
	CloseHandle(p->proc.hThread);
	delete p;
}

#else

struct VideoPipe {
	FILE *f = nullptr;
};

VideoPipe *videoPipeOpen(const char *commandLine) {
	FILE *f = popen(commandLine, "w");
	if (!f)
		return nullptr;
	VideoPipe *p = new VideoPipe();
	p->f = f;
	return p;
}

bool videoPipeWrite(VideoPipe *p, const void *data, uint32 size) {
	return fwrite(data, 1, size, p->f) == size;
}

void videoPipeClose(VideoPipe *p) {
	if (!p)
		return;
	pclose(p->f);
	delete p;
}

#endif

} // End of namespace Sci
