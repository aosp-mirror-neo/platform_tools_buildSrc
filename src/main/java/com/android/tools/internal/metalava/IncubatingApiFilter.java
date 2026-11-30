/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package com.android.tools.internal.metalava;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Removes {@code @org.gradle.api.Incubating} classes and members from a metalava signature file.
 *
 * <p>Metalava's {@code --hide-annotation} only applies to source inputs, not to signature files,
 * so the filtering is done on the signature text. In signature files each class starts on a line
 * with two spaces of indentation and ends with a line that is exactly {@code "  }"}, and each
 * member is a single line with four spaces of indentation. Nested classes are listed as separate
 * classes named {@code Outer.Inner}, so they are removed together with their outer class.
 */
final class IncubatingApiFilter {

    private static final Pattern INCUBATING = Pattern.compile("@org\\.gradle\\.api\\.Incubating\\b");
    private static final Pattern CLASS_NAME =
            Pattern.compile("\\b(?:class|interface|enum|@interface)\\s+([\\w.$]+)");

    private IncubatingApiFilter() {}

    static void removeIncubatingApis(Path input, Path output) throws IOException {
        List<String> lines = Files.readAllLines(input, StandardCharsets.UTF_8);
        Files.write(output, removeIncubatingApis(lines), StandardCharsets.UTF_8);
    }

    static List<String> removeIncubatingApis(List<String> lines) {
        List<String> result = new ArrayList<>(lines.size());
        Set<String> removedClasses = new HashSet<>();
        String currentPackage = "";
        boolean skippingClass = false;
        for (String line : lines) {
            if (line.startsWith("package ")) {
                currentPackage = line.substring("package ".length(), line.indexOf(' ', "package ".length()));
            } else if (skippingClass) {
                if (line.equals("  }")) {
                    skippingClass = false;
                }
                continue;
            } else if (line.startsWith("  ") && !line.startsWith("   ") && line.endsWith("{")) {
                String className = currentPackage + "." + getClassName(line);
                if (INCUBATING.matcher(line).find() || isNestedInRemovedClass(className, removedClasses)) {
                    removedClasses.add(className);
                    skippingClass = true;
                    continue;
                }
            } else if (line.startsWith("    ") && INCUBATING.matcher(line).find()) {
                continue;
            }
            result.add(line);
        }
        return result;
    }

    private static String getClassName(String classLine) {
        Matcher matcher = CLASS_NAME.matcher(classLine);
        if (!matcher.find()) {
            throw new IllegalStateException("Cannot find the class name in: " + classLine);
        }
        return matcher.group(1);
    }

    private static boolean isNestedInRemovedClass(String className, Set<String> removedClasses) {
        for (String removed : removedClasses) {
            if (className.startsWith(removed + ".")) {
                return true;
            }
        }
        return false;
    }
}
