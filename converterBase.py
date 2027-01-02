# -*- coding: utf-8 -*-
# !/usr/bin/env python3

# Base class for Docx converters
from __future__ import absolute_import, division, print_function

from collections import defaultdict

from docx.oxml.ns import qn
import langid  # For identifying language of text
import logging
import os
import re

logger = logging.getLogger('converterBase')
logger.setLevel(logging.INFO)

thisDefaultOutputFont = 'NotoSansRegular'


# Swap order of two items
def sub21(m):
    return m.group(2) + m.group(1)


class ConverterBase:
    def __init__(self, old_font_list=None, new_font=None,
                 default_output_font=thisDefaultOutputFont):

        self.defaultOutputFont = default_output_font
        # Remember what's being converted
        self.lang_converter_filename = None
        self.lang_code = 'unk'
        self.old_font_name = None
        self.forceFont = True  # May be used to set all font fields to the Unicode font

        self.encodingScripts = []  # If given, tells the Script of incoming characters
        self.oldFonts = []
        self.font_resize_factor = 1.0
        self.not_converted = {}

        self.old_font_name = None
        self.font_index = -1
        self.scriptIndex = 0. # Default

        self.detectLang = False  # Generally not used
        self.lang_detector = None

        self.unicode_fonts = []  # These must be set by the converter

        # This may be used for special formatting, e.g., keep a paragraph with next
        self.custom_paragraph_style = None
        #
        self.add_variant_selectors = False
        # This may be set up by the individual converter
        self.split_by_script = {}

        # Only convert fonts from the provided list. This can be overridden if needed.
        self.check_all_fonts = False

        if new_font:
            self.unicodeFont = new_font
        else:
            self.unicodeFont = default_output_font

        self.current_table = None

        self.set_complex_font = False

        # The fonts detected for conversion
        for item in old_font_list:
            if isinstance(item, list):
                self.oldFonts.append(item[0])
                self.encodingScripts.append(item[1])
            else:
                self.oldFonts.append(item)

        # A list of the fonts that can be substituted for the keys in this item
        self.font_substitution_options = {
        }
        # The chosen substitutions for font to be converted
        self.font_substitution = {
        }
        
        # If set, sets output font to be a complex script
        # This is needed for a number of Unicode scripts
        self.set_complex_font = False

        # Dictionary of script or other identifiers for conversions
        # of individual characters.
        self.description = ''

        # Range of characters for simple alphabetic
        self.first = chr(0x20)
        self.last = chr(0x7f)
        self.first_lower = chr(0x61)
        self.last_lower = chr(0x81)
        self.first_upper = chr(0x41)
        self.last_upper = chr(0x61)
        self.lowerOffset = ord(self.first_lower) - ord(self.first_upper)

        self.encoding = None
        self.debug = False  # False
        self.lower_mode = True
        self.sentence_mode = False
        self.handle_sentences = False

        # Recording information on the document details
        # Word frequency of the converted words
        self.collectConvertedWordFrequency = False
        self.convertedWordFrequency = {}

        # For reordering rules
        self.pattern_replace_list = []

        # For communicating to specific instances
        self.current_tag = ''

        # If set, can convert output characters to U+ representations
        self.output_u_mode = False
        self.not_converted_context = defaultdict(list)

        # Other options
        self.remove_returns_in_block = False
        self.download_as_zip = False

        # Special case for handling paragraphs to be kept on the same page
        self.check_to_keep_paragraphs_with_next = False  # TEMPORARY True
        self.paragraphs_to_update_with_keep = []
        self.in_keep_with_next_group = False
        self.paragraphs_to_update_with_keep = []

    def preprocess(self, text_in, current_tag):
        # Possibly do some preprocessing on each line, maybe dependent on a tab
        # or a regular expression
        return text_in

    def get_outfile_name(self, infile_name):
        name_split = os.path.splitext(infile_name)
        out_file_name = name_split[0] + '_Unicode' + name_split[-1]
        return out_file_name

    def set_script_range(self, first, last):
        self.first = chr(first)
        self.last = chr(last)

    def set_upper_case_range(self, first_upper, last_upper):
        self.first_upper = chr(first_upper)
        self.last_upper = chr(last_upper)

    def set_lower_case_range(self, first, last):
        self.first_lower = chr(first)
        self.last_lower = chr(last)
        self.lowerOffset = ord(self.first_lower) - ord(self.first_upper)

    def is_rtl(self):
        # Override for RTL language
        return False

    def unicode_to_u_plus(self, char):
        # Gives the string version of a Unicode code point
        return "U+" + hex(ord(char))[2:].upper().zfill(4)

    def convertText(self, in_text, font_text_info=None, font_index=0, inputFont=None):
        # Basic converter that takes an encoding map and applies that to the input text.
        # Take the data from the fontTextInfo field.
        convert_list = []
        encoding_map = self.encodingScripts.index([inputFont])
        tags = []
        for item in font_text_info:
            convert_list.append(
                self.convertString(item[0], tags, encoding_map))

        return ''.join(convert_list)

    def toLower(self, in_text):
        # Does this work for all scripts?
        return in_text.lower()

    def reorderText(self, in_text):
        # Next, move some code points in context to get proper Unicode ordering.
        new_text = in_text
        for pair in self.pattern_replace_list:
            try:
                new_text = re.sub(pair[0], pair[1], new_text)
            except BaseException as err:
                pass
        return new_text

    def tokenizeText(self, text_in):
        # New: split into Unicode characters. Simple.
        return list(text_in)

    def setScriptIndex(self, newIndex=0):
        # 0 = '', 1 = 'latn'
        self.scriptIndex = newIndex
        self.scriptToConvert = self.encodingScripts[self.scriptIndex]

    # Handles details of converting the text, including case conversion.
    def convertString(self, text_in, font_info,
                      conversion_map):
        # type: (object, object, object) -> object
        convertedList = []
        convertResult = ''

        tokens = self.tokenizeText(text_in)
        if not tokens:
            # print('????? WHY NO TOKENS in %s' % text_in)
            pass

        for c in tokens:
            # Special handling if needed
            if not c:
                continue
            out = c
            if c in conversion_map:
                out = conversion_map[c]
            else:
                out = c  # Don't remove things that are not defined.
                try:
                    key = '%s %s %s' % (self.encoding, c, hex(ord(c)))
                except:
                    logger.error('Cannot convert sequence >>%s<< in font %s. File = %s',
                                  c, font_info, self.lang_converter_filename)
                    out = c
                    continue
                if key not in self.not_converted:
                    self.not_converted[key] = 1
                    #for i in range(len(c)):
                    #    print('** Code point %s' % hex(ord(c[i])))
                    #print('Cannot convert %s in %s' % (c, self.encoding))
                else:
                    self.not_converted[key] += 1
                self.not_converted_context[key].append(text_in)

            # Special case for handling underlined text
            convertedList.append(out)

        try:
            convertResult = self.reorderText(''.join(convertedList))
        except TypeError as e:
            pass

        try:
            if self.lower_mode:
                convertResult = self.toLower(convertResult)
        except BaseException:
            pass

        return convertResult

    def setLowerMode(self, lower_expected):
        self.lower_mode = lower_expected

    def setSentenceMode(self, sentence_mode):
        self.lower_mode = sentence_mode

    def toSentenceCase(self, in_text):
        if not in_text:
            return in_text
        first = in_text[0].upper()
        return first + in_text[1:]

    # Implemented by specific class for language and script.
    def processParagraphRuns(self, p):
        # Handle the text within each paragraph
        logger.debug('processing paragraph runs text "%s"', p.text)
        if self.debug:
            print('converterBase processParagraphRuns (%s) text: "%s"' % (self.lang_code, p.text))
        # Empty runs can still carry a legacy font.
        runs = p.runs
        if not runs:
            return

        # Check on the language of the paragraph. May not convert.
        # Disabled
        if self.detectLang and p.text:
            detected = self.lang_detector.classify(p.text.strip())
            logger.debug('processing paragraph detected lang: "%s"', detected)
            if self.debug:
                print('self.detectLang: %s. Found %s in %s' % (self.detectLang,detected, p.text))
            if detected[0] in self.ignoreLangs:
                logger.debug('ignoring lang %s in  %s', detected[0], self.ignoreLangs)
                print('IGNORING detected lang %s in %s' % (detected, p.text))
                return

        for run in runs:
            try:
                text_to_convert = run.text
                scriptIndex = 0
                font_name = run.font.name
                # TODO: Check if unknown font regions should be converted.
                try:
                    scriptIndex = self.FONTS_TO_CONVERT.index(font_name)
                except BaseException as error:
                    logger.warning('Unknown font error %s: "%s" for text %s' % (error, font_name, text_to_convert))
                    if not self.check_all_fonts:
                        # Unknown fonts should not be examined
                        continue
                new_text = text_to_convert
                logger.debug('calling convertText. scriptIndex=%s, inputFont=%s', scriptIndex, font_name)
                logger.debug('converterBase in runs (%s %d) text: "%s"', font_name,scriptIndex, run.text)

                try:
                    new_text = self.convertText(text_to_convert, None, scriptIndex, inputFont=font_name)
                except BaseException as error:
                    logging.error('p.text failure in convertText: %s for text %s' % (error, p.text))
                    continue
                if self.debug:
                    print('converterBase in runs (%s) result: "%s"', (new_text))

                target_font = self.get_substitute_font_for(font_name)
                if new_text != text_to_convert:
                    try:
                        # Special processing for some types of runs
                        new_text = self.special_run_handling(new_text)
                        print('TRY SPECIAL %s' % new_text)
                    except:
                        pass
                    if self.set_complex_font:
                        run.font.complex_script = True

                    run.text = new_text
                    logger.debug('processing paragraph runs: NEW TEXT: "%s"', p.text)

                    try:
                        new_font_size = int(run.font.size * self.font_resize_factor)
                        run.font.size = new_font_size
                    except TypeError:
                        # There may be no associated font
                        pass

                elif text_to_convert and not target_font:
                    continue

                # Punctuation may need a new font even when its text is unchanged.
                # python-docx sets only ASCII and hAnsi, so set the complex-script
                # font explicitly to avoid retaining the legacy font in Word.
                target_font = target_font or self.unicodeFont
                run.font.name = target_font
                run.element.rPr.rFonts.set(qn('w:cs'), target_font)
            except ValueError as error:
                print('ValueError %s with p.text: %s' % (error, p.text))
                continue

        # Check on the font for the full paragraph
        try:
            self.FONTS_TO_CONVERT.index(p.style.font.name)
            p.style.font.name = self.get_substitute_font_for(p.style.font.name) or self.unicodeFont
        except ValueError:
            pass

        if self.handle_sentences:
            self.processSentences(p)

        try:
            if self.collectConvertedWordFrequency:
                self.updateWordsFrequencies(p)
        except BaseException:
            pass  # Not a fatal error

        return

    # Methods for word frequency information
    def setFrequencyCollection(self, new_state):
        self.collectConvertedWordFrequency = new_state

    def clearWordFrequencies(self):
        self.convertedWordFrequency.clear()

    # Adds a word to the word frequency list
    def addWordToFrequencyList(self, word):
        if word in self.convertedWordFrequency:
            self.convertedWordFrequency[word] += 1
        else:
            self.convertedWordFrequency[word] = 1

    def updateWordsFrequencies(self, paragraph):
        # implemented by specific converter class
        return

    def getWordFrequencies(self):
        return self.convertedWordFrequency

    def getSortedWordList(self):
        if self.convertedWordFrequency:
            return sorted(
                self.convertedWordFrequency.items(),
                key=lambda x: x[1],
                reverse=True
            )
        else:
            return None

    def getWordListByAlpha(self):
        if self.convertedWordFrequency:
            return sorted(
                self.convertedWordFrequency.items(),
                key=lambda x: x[0],
                reverse=True
            )
        else:
            return None

    def map_runs_to_paragraph_text_positions(self, paragraph):
        # Mapping of run starts & ends to text positions
        run_map = []
        pos = 0
        run_index = 0
        for run in paragraph.runs:
            if run.text:
                run_map.append((pos, pos + len(run.text) - 1, run, run_index))
                pos += len(run.text)
            run_index += 1
        return run_map

    def find_returns_in_paragraph(self, p):
        # Gives the ending indices of the runs that have \n
        # in this paragraph.
        # Used to find ends of some types of structures in a document
        end_indices = []
        index = 0
        for r in p.runs:
            if r.text.find('\n') >= 0:
                end_indices.append(index)
            index += 1
        # one after the last item
        end_indices.append(len(p.runs))
        return end_indices

    def get_substitute_fonts(self):
        # Returns dictionary of fonts that are available for conversion / substitution
        if self.debug:
            print('FONT_SUBSTITUTION_OPTIONS (%s): %s' % (self.lang_code, self.font_substitution_options))
        return self.font_substitution_options

    def get_substitute_font_for(self, old_font):
        return getattr(self, 'font_substitution', {}).get(old_font)

    def set_substitute_font(self, old_font, new_font):
            self.font_substitution[old_font] = new_font
