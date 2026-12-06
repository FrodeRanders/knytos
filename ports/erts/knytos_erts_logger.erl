%% SPDX-License-Identifier: Apache-2.0
%% Synchronous native logger handler; acceptance supplies no persistence receipt.
-module(knytos_erts_logger).
-export([adding_handler/1, changing_config/3, log/2]).

%% Explicit native formatting avoids legacy error_logger defaults, terminal
%% timestamps and regex newline folding. The I/O adapter frames newlines.
formatter() -> {logger_formatter,#{template => [level,": ",msg,"\n"],
                                 depth => 20,single_line => false,time_offset => 0}}.

adding_handler(Config) -> normalize(Config).

changing_config(_, _, New) ->
    Native = formatter(),
    case maps:get(formatter,New,Native) of
        Native -> normalize(New);
        _ -> {error,enotsup}
    end.

normalize(Config) ->
    Options = maps:get(config,Config,#{}),
    case Options of
        #{log_id := Id} when map_size(Options) =:= 1 -> configure(Config,Id);
        #{} when map_size(Options) =:= 0 -> configure(Config,<<"erts.otp">>);
        _ -> {error,invalid_native_log_config}
    end.

configure(Config,Id) ->
    case knytos_erts_io:valid_log_id(Id) of
        true -> {ok,Config#{formatter => formatter(),config => #{log_id => Id}}};
        false -> {error,invalid_native_log_id}
    end.

log(#{level := Level}=Event, #{formatter := {logger_formatter,Format},
                              config := #{log_id := Id}}) ->
    Severity = case Level of
        emergency -> 6;
        alert -> 6;
        critical -> 6;
        error -> 5;
        warning -> 4;
        notice -> 3;
        info -> 3;
        debug -> 2
    end,
    Text = logger_formatter:format(Event,Format),
    case knytos_erts_io:log(Severity,Id,unicode:characters_to_binary(Text)) of
        ok -> ok;
        Error -> erlang:error({native_log_write,Error})
    end.
